"""V36 exact wide arithmetic: Karatsuba, fused multiplication, GMP, Boost, Rust and exact replay.
Signed two's-complement 128 through 4096-bit operands; exact signed (2w+64)-bit results.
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
    if(!a||!b||!out||(k!=2&&k!=4&&k!=8&&k!=16&&k!=32&&k!=64)||n<1||n>MAXN||batch<1||batch>MAXB)return 0;
    for(int j=0;j<batch;j++){
        if(k==2)dot64<2>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else if(k==4)dot64<4>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else if(k==8)dot64<8>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else if(k==16)dot64<16>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else if(k==32)dot64<32>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else dot64<64>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
    }
    return 1;
}
// Independent exact base-2^32 signed-digit convolution. For n<=65536,
// |diagonal| <= n*128*(2^32-1)^2 < 2^87; signed 128-bit accumulator safe.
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
    if(!a||!b||!out||(k!=2&&k!=4&&k!=8&&k!=16&&k!=32&&k!=64)||n<1||n>MAXN||batch<1||batch>MAXB)return 0;
    for(int j=0;j<batch;j++){
        if(k==2)dot32<2>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else if(k==4)dot32<4>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else if(k==8)dot32<8>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else if(k==16)dot32<16>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else if(k==32)dot32<32>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
        else dot32<64>(a+size_t(j)*n*k,b+size_t(j)*n*k,out+j*(2*k+1),n);
    }
    return 1;
}
// Reconstruct an exact FP64 digit-product matrix. Each coefficient is an
// integer with abs <= n*(65535)^2; all signed diagonal totals fit int64.
extern "C" int combine16(const int64_t* M,U* out,int k,int n,int batch){
    if(!M||!out||(k!=2&&k!=4&&k!=8&&k!=16&&k!=32&&k!=64)||n<1||n>MAXN||batch<1||batch>MAXB)return 0;
    int d=4*k,words=2*k+1;int64_t bound=int64_t(n)*65535*65535;
    for(int t=0;t<batch;t++){
        int64_t diag[511]={};auto p=M+size_t(t)*d*d;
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
// Independent schoolbook, fused multiply-add and recursive Karatsuba variants.
template<int N> U subwords(U* dst,const U* a,const U* b){
    U borrow=0;
    for(int j=0;j<N;j++){W s=W(b[j])+borrow;dst[j]=a[j]-U(s);borrow=W(a[j])<s;}
    return borrow;
}
template<int N> bool absdiff(U* dst,const U* a,const U* b){
    bool neg=false;
    for(int j=N-1;j>=0;j--)if(a[j]!=b[j]){neg=a[j]<b[j];break;}
    if(neg)subwords<N>(dst,b,a);else subwords<N>(dst,a,b);
    return neg;
}
inline void add_at(U* dst,int cap,const U* src,int n,int off){
    U carry=0;int j=0;
    for(;j<n;j++){W z=W(dst[off+j])+src[j]+carry;dst[off+j]=U(z);carry=U(z>>64);}
    for(int q=off+j;carry&&q<cap;q++){W z=W(dst[q])+carry;dst[q]=U(z);carry=U(z>>64);}
}
inline void sub_at(U* dst,int cap,const U* src,int n){
    U borrow=0;
    for(int j=0;j<n;j++){W s=W(src[j])+borrow;U old=dst[j];dst[j]=old-U(s);borrow=W(old)<s;}
    for(int j=n;borrow&&j<cap;j++){U old=dst[j];dst[j]=old-1;borrow=old==0;}
}
template<int K> void mulkar(const U* a,const U* b,U* p){
    if constexpr(K<=8){mulmag<K>(a,b,p);}
    else{
        constexpr int M=K/2;
        // z0 and z2 are initially stored directly in their final positions.
        mulkar<M>(a,b,p);mulkar<M>(a+M,b+M,p+K);
        U da[M],db[M],diff[K],cross[K+1]={};
        bool sa=absdiff<M>(da,a+M,a),sb=absdiff<M>(db,b+M,b);
        mulkar<M>(da,db,diff);
        add_at(cross,K+1,p,K,0);add_at(cross,K+1,p+K,K,0);
        if(sa==sb)sub_at(cross,K+1,diff,K);else add_at(cross,K+1,diff,K,0);
        // cross = a0*b1+a1*b0, hence nonnegative and < 2*B^(2M).
        add_at(p,2*K,cross,K+1,M);
    }
}
template<int K> void fusedadd(U* acc,const U* a,const U* b){
    int na=K,nb=K;
    while(na&&a[na-1]==0)--na;
    while(nb&&b[nb-1]==0)--nb;
    for(int i=0;i<na;i++){
        if(!a[i])continue;
        U carry=0;
        for(int j=0;j<nb;j++){W z=W(a[i])*b[j]+acc[i+j]+carry;acc[i+j]=U(z);carry=U(z>>64);}
        for(int j=i+nb;carry&&j<2*K+1;j++){W z=W(acc[j])+carry;acc[j]=U(z);carry=U(z>>64);}
    }
}
template<int K,bool FUSED> void dotnew(const U* a,const U* b,U* out,int n){
    U pos[2*K+1]={},neg[2*K+1]={},x[K],y[K],p[2*K];bool sa,sb;
    for(int i=0;i<n;i++){
        magnitude<K>(a+i*K,x,sa);magnitude<K>(b+i*K,y,sb);
        U* acc=sa==sb?pos:neg;
        if constexpr(FUSED)fusedadd<K>(acc,x,y);
        else {mulkar<K>(x,y,p);accumulate<K>(acc,p);}
    }
    subwords<2*K+1>(out,pos,neg);
}
template<bool F> int dispatch_new(const U* a,const U* b,U* out,int k,int n,int batch){
    if(!a||!b||!out||(k!=2&&k!=4&&k!=8&&k!=16&&k!=32&&k!=64)||n<1||n>MAXN||batch<1||batch>MAXB)return 0;
    for(int j=0;j<batch;j++){
        auto x=a+size_t(j)*n*k;auto y=b+size_t(j)*n*k;auto z=out+j*(2*k+1);
        switch(k){
            case 2:dotnew<2,F>(x,y,z,n);break;
            case 4:dotnew<4,F>(x,y,z,n);break;
            case 8:dotnew<8,F>(x,y,z,n);break;
            case 16:dotnew<16,F>(x,y,z,n);break;
            case 32:dotnew<32,F>(x,y,z,n);break;
            case 64:dotnew<64,F>(x,y,z,n);break;
        }
    }
    return 1;
}
extern "C" int widekar(const U* a,const U* b,U* out,int k,int n,int batch){return dispatch_new<false>(a,b,out,k,n,batch);}
extern "C" int widefused(const U* a,const U* b,U* out,int k,int n,int batch){return dispatch_new<true>(a,b,out,k,n,batch);}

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
    if(!a||!b||!out||(k!=2&&k!=4&&k!=8&&k!=16&&k!=32&&k!=64)||n<1||n>65536||batch<1||batch>1024)return 0;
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
// GMP low-level optimized fixed-width accumulator (same wire contract).
extern "C" int widempn(const U* a,const U* b,U* out,int k,int n,int batch){
    if(sizeof(mp_limb_t)!=8||GMP_NUMB_BITS!=64||!a||!b||!out||(k!=2&&k!=4&&k!=8&&k!=16&&k!=32&&k!=64)||n<1||n>65536||batch<1||batch>1024)return 0;
    for(int t=0;t<batch;t++){
        mp_limb_t x[64],y[64],prod[128],pos[129]={},neg[129]={};
        for(int i=0;i<n;i++){
            const U* ax=a+(size_t(t)*n+i)*k;const U* by=b+(size_t(t)*n+i)*k;
            bool sa=ax[k-1]>>63,sb=by[k-1]>>63;U ca=sa,cb=sb;
            for(int j=0;j<k;j++){
                x[j]=(sa?~ax[j]:ax[j])+ca;y[j]=(sb?~by[j]:by[j])+cb;
                ca=ca&&x[j]==0;cb=cb&&y[j]==0;
            }
            mpn_mul_n(prod,x,y,k);
            auto acc=sa==sb?pos:neg;acc[2*k]+=mpn_add_n(acc,acc,prod,2*k);
        }
        mp_limb_t z[129];mpn_sub_n(z,pos,neg,2*k+1);std::memcpy(out+t*(2*k+1),z,8*(2*k+1));
    }
    return 1;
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
        need(type(bits) is int and bits in (128,256,512,1024,2048,4096),'operand width')
        need(type(length) is int and 1<=length<=65536 and type(batch) is int and 1<=batch<=1024,'shape')
        need(bits//8*length*batch<=128*1024**2,'memory contract')
        size=bits//8*length*batch
        need(type(left) is bytes and type(right) is bytes and len(left)==size and len(right)==size,'packed shape')
        self.bits=bits;self.length=length;self.batch=batch;self.left=left;self.right=right
        self.identity=h(canonical({'contract':'wide-dot-i128-i4096-v3','width':bits,'length':length,'batch':batch,'left':h(left),'right':h(right)}));self._locked=True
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
    def __init__(self,work,external=False):
        need(sys.byteorder=='little','little-endian host required')
        self.work=pathlib.Path(work);self.work.mkdir(parents=True,exist_ok=True)
        self.lib=self._compile('wide36',CPP,[],['wide64','wide32','combine16','widekar','widefused'])
        self.gmp=None;self.gmp_error=None
        try:self.gmp=self._compile('wide36_gmp',GMP_CPP,['-lgmp'],['widegmp','widempn'])
        except (OSError,subprocess.CalledProcessError) as e:self.gmp_error=str(e)+' '+str(getattr(e,'stderr',b''))[-900:]
        self.boost=None;self.rust=None;self.fastpack=None;self.external_errors={}
        self._setup_pack()
        if external:self._setup_external()
    def _compile(self,name,src,extra,functions):
        cpp=self.work/(name+'.cpp');so=self.work/(name+'.so');cpp.write_text(src)
        subprocess.run(['g++','-O3','-march=native','-std=c++17','-fPIC','-shared',str(cpp),'-o',str(so),*extra],check=True,capture_output=True,timeout=120)
        lib=C.CDLL(str(so))
        for f in functions:
            fn=getattr(lib,f);fn.argtypes=[C.c_void_p]* (2 if f=='combine16' else 3)+[C.c_int]*3;fn.restype=C.c_int
        return lib
    def compute(self,req,method='native'):
        need(isinstance(req,WideRequest),'request type')
        a=np.require(np.frombuffer(req.left,dtype='<u8'),requirements=['A','C']);b=np.require(np.frombuffer(req.right,dtype='<u8'),requirements=['A','C'])
        out=np.empty((req.batch,2*req.bits//64+1),dtype='<u8')
        fn={'native':self.lib.wide64,'karatsuba':self.lib.widekar,'fused':self.lib.widefused,'independent':self.lib.wide32,'gmp':self.gmp.widegmp if self.gmp else None,'mpn':self.gmp.widempn if self.gmp else None,'boost':self.boost.wideboost if getattr(self,'boost',None) else None,'rust':self.rust.widerust if getattr(self,'rust',None) else None}.get(method)
        need(fn is not None,'unavailable method')
        need(fn(a.ctypes.data,b.ctypes.data,out.ctypes.data,req.bits//64,req.length,req.batch)==1,'native contract')
        return out.tobytes()
    def verify(self,req,result):
        if type(result) is not bytes or len(result)!=req.result_bytes*req.batch:return False
        return self.compute(req,'gmp' if self.gmp else 'independent')==result
    def certified(self,req,method='native',verifier='independent'):
        need(method!=verifier,'producer and verifier must differ')
        out=self.compute(req,method);need(self.compute(req,verifier)==out,'exact independent mismatch');return out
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
        return {'contract':'wide-dot-i128-i4096-v3','request_sha256':req.identity,'result_sha256':h(result),'verifier':('gmp-mpz-exact-v1' if self.gmp else 'independent-base32-exact-v1'),'certificate_valid':True,'request_bound':True,'policy_authorized':False,'proof_evidence':'runtime_exact_replay','provenance':'unauthenticated'}
    def verify_receipt(self,expected_req,result,receipt):
        if not isinstance(receipt,dict):return False
        if type(result) is not bytes:return False
        expected={'contract':'wide-dot-i128-i4096-v3','request_sha256':expected_req.identity,'result_sha256':h(result),'verifier':('gmp-mpz-exact-v1' if self.gmp else 'independent-base32-exact-v1'),'certificate_valid':True,'request_bound':True,'policy_authorized':False,'proof_evidence':'runtime_exact_replay','provenance':'unauthenticated'}
        try:return canonical(receipt)==canonical(expected) and self.verify(expected_req,result)
        except (TypeError,ValueError,RecursionError):return False
    def recover(self,req,candidate):
        # Detection by exact replay; recompute only after a failed check.
        if self.verify(req,candidate):return candidate,False
        out=self.compute(req,'karatsuba');need(self.verify(req,out),'recovery failed');return out,True


# In-process Baselines compiled against exactly the same packed signed input.
BOOST_CPP=r"""
#include <boost/multiprecision/cpp_int.hpp>
#include <boost/multiprecision/cpp_int/import_export.hpp>
#include <cstdint>
#include <cstring>
#include <vector>
#include <iterator>
using boost::multiprecision::cpp_int;
using U=uint64_t;
extern "C" int wideboost(const U* a,const U* b,U* out,int k,int n,int batch){
    if(!a||!b||!out||(k!=2&&k!=4&&k!=8&&k!=16&&k!=32&&k!=64)||n<1||n>65536||batch<1||batch>1024)return 0;
    cpp_int mod=cpp_int(1)<<(64*k),outmod=cpp_int(1)<<(64*(2*k+1));
    for(int t=0;t<batch;t++){
        cpp_int total=0;
        for(int i=0;i<n;i++){
            const U* aa=a+(size_t(t)*n+i)*k;const U* bb=b+(size_t(t)*n+i)*k;
            cpp_int x,y;import_bits(x,aa,aa+k,64,false);import_bits(y,bb,bb+k,64,false);
            if(aa[k-1]>>63)x-=mod;if(bb[k-1]>>63)y-=mod;
            total+=x*y;
        }
        if(total<0)total+=outmod;
        std::vector<U> v;export_bits(total,std::back_inserter(v),64,false);
        if(v.size()>size_t(2*k+1))return 0;
        auto z=out+t*(2*k+1);std::memset(z,0,(2*k+1)*8);std::memcpy(z,v.data(),v.size()*8);
    }
    return 1;
}
"""
RUST_SRC=r"""
use num_bigint::{BigInt,Sign};
use std::{slice,panic::{catch_unwind,AssertUnwindSafe}};
#[no_mangle]
pub extern "C" fn widerust(a:*const u8,b:*const u8,out:*mut u8,k:i32,n:i32,batch:i32)->i32{
    if a.is_null()||b.is_null()||out.is_null()||![2,4,8,16,32,64].contains(&k)||n<1||n>65536||batch<1||batch>1024{return 0;}
    let (k,n,batch)=(k as usize,n as usize,batch as usize);
    let w=k*8;let ow=(2*k+1)*8;let size=w*n*batch;
    let result=catch_unwind(AssertUnwindSafe(||unsafe{
        let a=slice::from_raw_parts(a,size);let b=slice::from_raw_parts(b,size);let out=slice::from_raw_parts_mut(out,ow*batch);
        for t in 0..batch{
            let mut sum=BigInt::from(0);
            for i in 0..n{
                let q=(t*n+i)*w;
                sum+=BigInt::from_signed_bytes_le(&a[q..q+w])*BigInt::from_signed_bytes_le(&b[q..q+w]);
            }
            let fill=if sum.sign()==Sign::Minus{255}else{0};
            let v=sum.to_signed_bytes_le();if v.len()>ow{return false;}
            let z=&mut out[t*ow..(t+1)*ow];z.fill(fill);z[..v.len()].copy_from_slice(&v);
        }
        true
    }));
    if matches!(result,Ok(true)){1}else{0}
}
"""
CARGO_TOML="""[package]
name="sharkbench_rust36"
version="0.1.0"
edition="2021"
[lib]
crate-type=["cdylib"]
[dependencies]
num-bigint="=0.4.6"
"""
PACK_CPP=r"""
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <cstring>
static PyObject* pack(PyObject*, PyObject* args){
    PyObject* values;int w;
    if(!PyArg_ParseTuple(args,"Oi",&values,&w))return nullptr;
    if((w!=16&&w!=32&&w!=64&&w!=128&&w!=256&&w!=512)||(!PyList_CheckExact(values)&&!PyTuple_CheckExact(values))){
        PyErr_SetString(PyExc_ValueError,"exact list/tuple and supported width required");return nullptr;
    }
    Py_ssize_t n=PySequence_Fast_GET_SIZE(values);
    if(n>Py_ssize_t(128*1024*1024/w)){PyErr_SetString(PyExc_ValueError,"input cap");return nullptr;}
    PyObject* result=PyBytes_FromStringAndSize(nullptr,n*w);if(!result)return nullptr;
    auto dst=(unsigned char*)PyBytes_AS_STRING(result);
    for(Py_ssize_t j=0;j<n;j++){
        PyObject* v=PySequence_Fast_GET_ITEM(values,j);
        if(!PyLong_CheckExact(v)){Py_DECREF(result);PyErr_SetString(PyExc_TypeError,"exact Python int required");return nullptr;}
#if PY_VERSION_HEX >= 0x030D0000
        // An extra sign byte makes the signed-width edge check explicit.
        unsigned char buf[513];auto s=PyLong_AsNativeBytes(v,buf,w+1,Py_ASNATIVEBYTES_LITTLE_ENDIAN);
        if(s<0){Py_DECREF(result);return nullptr;}
        if(s>w+1||buf[w]!=((buf[w-1]&128)?255:0)){
            Py_DECREF(result);PyErr_SetString(PyExc_OverflowError,"signed operand width");return nullptr;
        }
        std::memcpy(dst+j*w,buf,w);
#else
        // CPython 3.12 compatibility; non-stable API, deliberately version scoped.
        if(_PyLong_AsByteArray((PyLongObject*)v,dst+j*w,w,1,1)<0){Py_DECREF(result);return nullptr;}
#endif
    }
    return result;
}
static PyMethodDef methods[]={{"pack",pack,METH_VARARGS,"Pack exact signed fixed-width ints."},{nullptr,nullptr,0,nullptr}};
static PyModuleDef module={PyModuleDef_HEAD_INIT,"fastpack36",nullptr,-1,methods};
PyMODINIT_FUNC PyInit_fastpack36(void){return PyModule_Create(&module);}
"""
def _pack_setup(self):
    import sysconfig,importlib.util
    cpp=self.work/'fastpack36.cpp';cpp.write_text(PACK_CPP)
    so=self.work/('fastpack36'+sysconfig.get_config_var('EXT_SUFFIX'))
    try:
        subprocess.run(['g++','-O3','-march=native','-std=c++17','-fPIC','-shared','-I'+sysconfig.get_paths()['include'],str(cpp),'-o',str(so)],check=True,capture_output=True,timeout=90)
        spec=importlib.util.spec_from_file_location('fastpack36',so);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);self.fastpack=mod
    except Exception as e:self.external_errors['fastpack']=str(e)+' '+str(getattr(e,'stderr',b''))[-1000:]
def _external_setup(self):
    try:self.boost=self._compile('wide36_boost',BOOST_CPP,[],['wideboost'])
    except Exception as e:self.external_errors['boost']=str(e)+' '+str(getattr(e,'stderr',b''))[-1000:]
    rust=self.work/'rust36';(rust/'src').mkdir(parents=True,exist_ok=True);(rust/'Cargo.toml').write_text(CARGO_TOML);(rust/'src/lib.rs').write_text(RUST_SRC)
    try:
        env=os.environ.copy();env['RUSTFLAGS']='-C target-cpu=native';p=subprocess.run(['cargo','build','--release'],cwd=rust,env=env,check=True,capture_output=True,timeout=240)
        lib=C.CDLL(str(rust/'target/release/libsharkbench_rust36.so'));lib.widerust.argtypes=[C.c_void_p]*3+[C.c_int]*3;lib.widerust.restype=C.c_int;self.rust=lib
    except Exception as e:self.external_errors['rust']=str(e)+' '+str(getattr(e,'stderr',b''))[-1500:]
WideEngine._setup_pack=_pack_setup
WideEngine._setup_external=_external_setup

