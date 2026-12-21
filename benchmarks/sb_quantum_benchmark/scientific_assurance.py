"""Experimental optional SharkByte scientific extension.
Signed two's-complement 128/256-bit operands; exact 320/576-bit signed results.
No changes to core SharkByte syntax, Certify contracts, or authorization.
"""
import os,sys,json,time,hashlib,statistics,pathlib,subprocess,zipfile,ctypes as C,random,math,platform,uuid,struct
import numpy as np
CPP=r"""
#include <cstdint>
#include <cstring>
#include <array>
#include <limits>
using U=uint64_t;using W=__uint128_t;using S=__int128_t;
constexpr int MAXN=65536,MAXB=1024;
template<int K> void magnitude(const U* x,U* a,bool& negative){
    negative=bool(x[K-1]>>63);
    U carry=negative;
    for(int j=0;j<K;j++){
        U v=negative?~x[j]:x[j];
        a[j]=v+carry;carry=carry && a[j]==0;
    }
}
template<int K> void mulmag(const U* a,const U* b,U* p){
    for(int i=0;i<2*K;i++)p[i]=0;
    for(int i=0;i<K;i++){
        U carry=0;
        for(int j=0;j<K;j++){
            W z=W(a[i])*b[j]+p[i+j]+carry;
            p[i+j]=U(z);carry=U(z>>64);
        }
        p[i+K]=carry;
    }
}
template<int K> void accumulate(U* acc,const U* p){
    U carry=0;
    for(int j=0;j<2*K;j++){
        W z=W(acc[j])+p[j]+carry;acc[j]=U(z);carry=U(z>>64);
    }
    acc[2*K]+=carry;
}
template<int K> void dot64(const U* a,const U* b,U* out,int n){
    U pos[2*K+1]={},neg[2*K+1]={},x[K],y[K],p[2*K];bool sa,sb;
    for(int i=0;i<n;i++){
        magnitude<K>(a+i*K,x,sa);magnitude<K>(b+i*K,y,sb);
        mulmag<K>(x,y,p);accumulate<K>(sa==sb?pos:neg,p);
    }
    U borrow=0;
    for(int j=0;j<2*K+1;j++){
        W sub=W(neg[j])+borrow;out[j]=pos[j]-U(sub);
        borrow=W(pos[j])<sub;
    }
}
extern "C" int wide64(const U* a,const U* b,U* out,int k,int n,int batch){
    if(!a||!b||!out||(k!=2&&k!=4)||n<1||n>MAXN||batch<1||batch>MAXB)return 0;
    for(int j=0;j<batch;j++){
        if(k==2)dot64<2>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else dot64<4>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
    }
    return 1;
}
// Independent exact base-2^32 signed-digit convolution. For n<=65536,
// |diagonal| <= n*8*(2^32-1)^2 < 2^83; signed 128-bit accumulator safe.
template<int K> void dot32(const U* a,const U* b,U* out,int n){
    constexpr int D=2*K;S diag[2*D-1]={};int64_t x[D],y[D];
    for(int i=0;i<n;i++){
        for(int j=0;j<K;j++){
            U aa=a[i*K+j],bb=b[i*K+j];
            x[2*j]=uint32_t(aa);y[2*j]=uint32_t(bb);
            x[2*j+1]=int64_t(uint32_t(aa>>32));y[2*j+1]=int64_t(uint32_t(bb>>32));
            if(j==K-1){if(aa>>63)x[2*j+1]-=int64_t(U(1)<<32);if(bb>>63)y[2*j+1]-=int64_t(U(1)<<32);}
        }
        for(int j=0;j<D;j++)for(int l=0;l<D;l++)diag[j+l]+=S(x[j])*y[l];
    }
    S carry=0;std::memset(out,0,(2*K+1)*sizeof(U));
    for(int j=0;j<4*K+2;j++){
        S v=carry+(j<2*D-1?diag[j]:0);
        uint32_t d=uint32_t(v);carry=(v-S(d))/S(U(1)<<32);out[j/2]|=U(d)<<(32*(j%2));
    }
}
extern "C" int wide32(const U* a,const U* b,U* out,int k,int n,int batch){
    if(!a||!b||!out||(k!=2&&k!=4)||n<1||n>MAXN||batch<1||batch>MAXB)return 0;
    for(int j=0;j<batch;j++){
        if(k==2)dot32<2>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else dot32<4>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
    }
    return 1;
}
// Reconstruct an exact FP64 digit-product matrix. Each coefficient is an
// integer with abs <= n*(65535)^2; all signed diagonal totals fit int64.
extern "C" int combine16(const int64_t* M,U* out,int k,int n,int batch){
    if(!M||!out||(k!=2&&k!=4)||n<1||n>MAXN||batch<1||batch>MAXB)return 0;
    int d=4*k,words=2*k+1;int64_t bound=int64_t(n)*65535*65535;
    for(int t=0;t<batch;t++){
        int64_t diag[31]={};auto p=M+size_t(t)*d*d;
        for(int i=0;i<d;i++)for(int j=0;j<d;j++){
            int64_t x=p[i*d+j];if(x>bound||x<-bound)return 0;diag[i+j]+=x;
        }
        int64_t carry=0;U* a=out+t*words;std::memset(a,0,words*sizeof(U));
        for(int j=0;j<4*words;j++){
            int64_t z=carry+(j<2*d-1?diag[j]:0);
            uint16_t r=uint16_t(z);carry=(z-int64_t(r))/65536;
            a[j/4]|=U(r)<<(16*(j%4));
        }
    }
    return 1;
}
"""
GMP_CPP=r"""
#include <gmp.h>
#include <cstdint>
#include <cstring>
using U=uint64_t;
static void signed_import(mpz_t z,const U* a,int k,mpz_t mod){
    mpz_import(z,k,-1,8,0,0,a);
    if(a[k-1]>>63)mpz_sub(z,z,mod);
}
extern "C" int widegmp(const U* a,const U* b,U* out,int k,int n,int batch){
    if(!a||!b||!out||(k!=2&&k!=4)||n<1||n>65536||batch<1||batch>1024)return 0;
    mpz_t x,y,z,mod;mpz_inits(x,y,z,mod,nullptr);mpz_set_ui(mod,1);mpz_mul_2exp(mod,mod,64*k);
    for(int t=0;t<batch;t++){
        mpz_set_ui(z,0);
        for(int j=0;j<n;j++){
            signed_import(x,a+(size_t(t)*n+j)*k,k,mod);signed_import(y,b+(size_t(t)*n+j)*k,k,mod);mpz_addmul(z,x,y);
        }
        mpz_fdiv_r_2exp(z,z,64*(2*k+1));size_t count=0;
        std::memset(out+t*(2*k+1),0,(2*k+1)*8);mpz_export(out+t*(2*k+1),&count,-1,8,0,0,z);
    }
    mpz_clears(x,y,z,mod,nullptr);return 1;
}
"""
def need(ok,msg="verification rejected"):
    if not bool(ok):raise ValueError(msg)
def h(b):return hashlib.sha256(b).hexdigest()
def canonical(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def fhash(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
class WideRequest:
    """Immutable bytes; little-endian signed fixed-width operands."""
    __slots__=('bits','length','batch','left','right','identity','_locked')
    def __init__(self,bits,length,batch,left,right):
        need(type(bits) is int and bits in (128,256),'operand width')
        need(type(length) is int and 1<=length<=65536 and type(batch) is int and 1<=batch<=1024,'shape')
        need(bits//8*length*batch<=128*1024**2,'memory contract')
        size=bits//8*length*batch
        need(type(left) is bytes and type(right) is bytes and len(left)==size and len(right)==size,'packed shape')
        self.bits=bits;self.length=length;self.batch=batch;self.left=left;self.right=right
        self.identity=h(canonical({'contract':'wide-dot-i128-i256-v1','width':bits,'length':length,'batch':batch,'left':h(left),'right':h(right)}));self._locked=True
    def __setattr__(self,k,v):
        if getattr(self,'_locked',False):raise AttributeError('immutable request')
        object.__setattr__(self,k,v)
    @property
    def result_bytes(self):return (2*self.bits//64+1)*8
    def encode(self,values):
        need(len(values)==self.batch,'result batch')
        return b''.join(int(x).to_bytes(self.result_bytes,'little',signed=True) for x in values)
    def decode(self,buf):
        need(type(buf) is bytes and len(buf)==self.batch*self.result_bytes,'result width')
        p=self.result_bytes;return [int.from_bytes(buf[i:i+p],'little',signed=True) for i in range(0,len(buf),p)]
def pack_values(values,bits):
    return b''.join(x.to_bytes(bits//8,'little',signed=True) for x in values)
def unpack_values(buf,bits):
    k=bits//8;return [int.from_bytes(buf[j:j+k],'little',signed=True) for j in range(0,len(buf),k)]
def py_dot(a,b,n,batch):
    return [sum(x*y for x,y in zip(a[j*n:(j+1)*n],b[j*n:(j+1)*n])) for j in range(batch)]
def py_packed(req):
    return req.encode(py_dot(unpack_values(req.left,req.bits),unpack_values(req.right,req.bits),req.length,req.batch))
class WideEngine:
    """Optional extension service; deterministic independent arithmetic verification."""
    def __init__(self,work):
        need(sys.byteorder=='little','little-endian host required')
        self.work=pathlib.Path(work);self.work.mkdir(parents=True,exist_ok=True)
        self.lib=self._compile('wide34',CPP,[],['wide64','wide32','combine16'])
        self.gmp=None;self.gmp_error=None
        try:self.gmp=self._compile('wide34_gmp',GMP_CPP,['-lgmp'],['widegmp'])
        except (OSError,subprocess.CalledProcessError) as e:self.gmp_error=str(e)
    def _compile(self,name,src,extra,functions):
        cpp=self.work/(name+'.cpp');so=self.work/(name+'.so');cpp.write_text(src)
        subprocess.run(['g++','-O3','-std=c++17','-fPIC','-shared',str(cpp),'-o',str(so),*extra],check=True,capture_output=True)
        lib=C.CDLL(str(so))
        for f in functions:
            fn=getattr(lib,f);fn.argtypes=[C.c_void_p]* (2 if f=='combine16' else 3)+[C.c_int]*3;fn.restype=C.c_int
        return lib
    def compute(self,req,method='native'):
        need(isinstance(req,WideRequest),'request type')
        a=np.frombuffer(req.left,dtype='<u8');b=np.frombuffer(req.right,dtype='<u8')
        out=np.empty((req.batch,2*req.bits//64+1),dtype='<u8')
        fn={'native':self.lib.wide64,'independent':self.lib.wide32,'gmp':self.gmp.widegmp if self.gmp else None}.get(method)
        need(fn is not None,'unavailable method')
        need(fn(a.ctypes.data,b.ctypes.data,out.ctypes.data,req.bits//64,req.length,req.batch)==1,'native contract')
        return out.tobytes()
    def verify(self,req,result):
        if type(result) is not bytes or len(result)!=req.result_bytes*req.batch:return False
        return self.compute(req,'independent')==result
    def certified(self,req,method='native'):
        out=self.compute(req,method);need(self.verify(req,out),'exact independent mismatch');return out
    def gpu(self,req,torch):
        # Exact signed base-2^16 representation, FP64 GEMM has zero rounding
        # for all integer intermediate sums bounded by n*65535^2 < 2^53.
        def digits(x):
            z=np.frombuffer(x,dtype='<u2').reshape(req.batch,req.length,req.bits//16).astype(np.int32)
            z[:,:,-1]-=(z[:,:,-1]>=32768)*65536
            return torch.from_numpy(z).to('cuda',dtype=torch.float64)
        A=digits(req.left);B=digits(req.right)
        M=torch.bmm(A.transpose(1,2),B).cpu().numpy()
        need(np.isfinite(M).all() and np.array_equal(M,np.rint(M)) and np.max(np.abs(M))<=req.length*65535**2,'GPU digit result')
        M=np.ascontiguousarray(M,dtype=np.int64)
        out=np.empty((req.batch,2*req.bits//64+1),dtype='<u8')
        need(self.lib.combine16(M.ctypes.data,out.ctypes.data,req.bits//64,req.length,req.batch)==1,'reconstruction')
        return out.tobytes()
    def receipt(self,req,result):
        need(self.verify(req,result),'invalid arithmetic')
        return {'contract':'wide-dot-i128-i256-v1','request_sha256':req.identity,'result_sha256':h(result),'verifier':'independent-base32-exact-v1','certificate_valid':True,'request_bound':True,'policy_authorized':False,'proof_evidence':'runtime_exact_replay','provenance':'unauthenticated'}
    def verify_receipt(self,expected_req,result,receipt):
        if not isinstance(receipt,dict):return False
        if type(result) is not bytes:return False
        expected={'contract':'wide-dot-i128-i256-v1','request_sha256':expected_req.identity,'result_sha256':h(result),'verifier':'independent-base32-exact-v1','certificate_valid':True,'request_bound':True,'policy_authorized':False,'proof_evidence':'runtime_exact_replay','provenance':'unauthenticated'}
        try:return canonical(receipt)==canonical(expected) and self.verify(expected_req,result)
        except (TypeError,ValueError,RecursionError):return False
    def recover(self,req,candidate):
        # Detection by exact replay; recompute only after a failed check.
        if self.verify(req,candidate):return candidate,False
        out=self.compute(req);need(self.verify(req,out),'recovery failed');return out,True

# Optional structured quantum adapter: deterministic inverse certificate for
# H on the first h qubits followed by x,z,s,cx. Not the core language API.
def structured_validate(n,h,g):
    need(type(n) is int and type(h) is int and 1<=h<=n<=60 and h<=24 and len(g)<=128,'quantum shape')
    for op,q,t in g:
        need(op in ('x','z','s','cx') and type(q) is int and 0<=q<n and (op!='cx' or type(t) is int and 0<=t<n and q!=t),'gate contract')
def structured_apply(i,p,g,inverse=False):
    for op,q,t in reversed(g) if inverse else g:
        if op=='x':i=i^(1<<q)
        elif op=='cx':i=i^(((i>>q)&1)<<t)
        elif op=='z':p=(p+2*((i>>q)&1))&3
        elif op=='s':p=(p+(-1 if inverse else 1)*((i>>q)&1))&3
    return i,p
def structured_produce(n,h,g):
    structured_validate(n,h,g);i=np.arange(1<<h,dtype=np.int64);p=np.zeros_like(i)
    i,p=structured_apply(i,p,g);order=np.argsort(i);return i[order],p[order]
def structured_verify(n,h,g,state):
    structured_validate(n,h,g);i,p=state
    if i.dtype!=np.int64 or p.dtype!=np.int64 or i.shape!=(1<<h,) or p.shape!=i.shape:return False
    if np.any(i<0) or np.any(i>=1<<n) or np.any(p<0) or np.any(p>3) or np.any(i[1:]<=i[:-1]):return False
    a,b=structured_apply(i,p,g,True);return not np.any((a<0)|(a>=1<<h)|(b!=0))
