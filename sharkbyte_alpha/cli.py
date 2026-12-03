"""Local VM and classical statevector CLI; experimental and resource bounded."""
import argparse, hashlib, json, pathlib, platform, re, sys
from . import __version__, vm, quantum

MAX_SOURCE_BYTES=65536
VM_STEPS=50_000_000

def digest(b): return hashlib.sha256(b).hexdigest()
def canonical(obj): return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('utf8')
def read_source(path):
    p=pathlib.Path(path)
    with p.open('rb') as f:data=f.read(MAX_SOURCE_BYTES+1)
    if len(data)>MAX_SOURCE_BYTES:raise ValueError('source exceeds 65536 UTF-8 bytes')
    return data.decode('utf8')
def parse_quantum(source):
    match=re.fullmatch(r'\s*quantum\s+[A-Za-z_][A-Za-z_0-9]*\s*\{(.*)\}\s*',source,re.DOTALL)
    return quantum.parse(match.group(1) if match else source)
def envelope(source,mode,result,binary=None):
    body={'schema':1,'toolchain_version':__version__,'mode':mode,'source':source,
          'source_sha256':digest(source.encode('utf8')),'result':result}
    if binary is not None:body['bytecode_hex']=binary.hex();body['bytecode_sha256']=digest(binary)
    return {**body,'record_sha256':digest(canonical(body))}
def verify(record, *, expected_rust_worker_sha256=None):
    if not isinstance(record,dict) or record.get('schema')!=1:raise ValueError('invalid record schema')
    body={k:v for k,v in record.items() if k!='record_sha256'}
    if not isinstance(record.get('record_sha256'),str) or digest(canonical(body))!=record['record_sha256']:raise ValueError('record hash mismatch')
    source=record.get('source')
    if not isinstance(source,str) or digest(source.encode('utf8'))!=record.get('source_sha256'):raise ValueError('source hash mismatch')
    if 'bytecode_hex' in record:
        raw=bytes.fromhex(record['bytecode_hex'])
        if digest(raw)!=record.get('bytecode_sha256'):raise ValueError('bytecode hash mismatch')
    verdict = {'status':'INTEGRITY_VERIFIED','note':'Hashes are unkeyed; verification does not prove authorship or correctness.'}
    if expected_rust_worker_sha256 is not None:
        if not isinstance(expected_rust_worker_sha256, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', expected_rust_worker_sha256):
            raise ValueError('expected Rust worker SHA-256 must be exactly 64 hexadecimal digits')
        result = record.get('result')
        if (record.get('mode') != 'quantum' or not isinstance(result, dict)
                or result.get('backend') != 'rust_statevector_simulator'
                or result.get('worker_protocol') != 'SBQ1'
                or result.get('worker_sha256') != expected_rust_worker_sha256.lower()):
            raise ValueError('recorded Rust worker SHA-256 does not match the expected pin')
        verdict['recorded_rust_worker_sha256_matches_expected'] = True
    return verdict
def main(argv=None):
    parser=argparse.ArgumentParser(prog='sharkbyte');parser.add_argument('--version',action='version',version='SharkByte standalone '+__version__)
    sub=parser.add_subparsers(dest='command',required=True);sub.add_parser('doctor')
    run=sub.add_parser('run');run.add_argument('source');run.add_argument('--mode',choices=('classical','quantum','hybrid'),default='classical');run.add_argument('--backend',default='vm');run.add_argument('--summary',action='store_true',help='print a human summary; requires --output to preserve the full record');run.add_argument('--output',help='create a new UTF-8 JSON execution record')
    run.add_argument('--memory-mib', type=int, help='auto backend state-memory planning budget (default 256 MiB)')
    run.add_argument('--rust-worker', help='explicit path to a trusted SharkByte Rust worker (requires --mode quantum --backend rust)')
    run.add_argument('--rust-worker-sha256', help='expected SHA-256 of the trusted Rust executable (required for --backend rust)')
    batch=sub.add_parser('quantum-batch', help='evaluate a bounded array of independent quantum sources')
    batch.add_argument('manifest', help='JSON array of SharkByte quantum source strings')
    batch.add_argument('--backend', choices=('python', 'python-real', 'rust-batch'), default='python')
    batch.add_argument('--rust-worker')
    batch.add_argument('--rust-worker-sha256')
    batch.add_argument('--output', help='write the batch receipt to a new file instead of stdout')
    batch.add_argument('--experimental-exact-reference', action='store_true',
                       help='opt in to rigorous final-state integer/interval verification instead of the matrix reference')
    batch.add_argument('--profile', help='write directly timed command stages to a new JSON file')
    qasm=sub.add_parser('qasm');qasm.add_argument('source');qasm.add_argument('--output',required=True)
    v=sub.add_parser('verify-run');v.add_argument('record')
    v.add_argument('--expected-rust-worker-sha256', help='also compare the recorded worker digest with this pin')
    for group in ('web','app'):
        gp=sub.add_parser(group,help='create, build, or serve a SharkByte '+group+' project')
        actions=gp.add_subparsers(dest=group+'_action',required=True)
        new=actions.add_parser('new');new.add_argument('name');new.add_argument('--path')
        build=actions.add_parser('build');build.add_argument('project');build.add_argument('--output')
        serve=actions.add_parser('serve');serve.add_argument('project');serve.add_argument('--port',type=int,default=8121)
    args=parser.parse_args(argv)
    try:
        if args.command == 'quantum-batch':
            from .rust_quantum_batch import run_command
            return run_command(args)
        if args.command in ('web','app'):
            from . import web as web_builder
            action = getattr(args, args.command + '_action')
            if action == 'new':
                path = pathlib.Path(args.path) if args.path else pathlib.Path(args.name)
                value=web_builder.new_project(args.name,path,app=args.command=='app')
            else:
                project=pathlib.Path(args.project)
                if not project.is_dir(): raise ValueError('project directory does not exist: '+str(project))
                source=project/'sharkbyte.web.json'
                output=pathlib.Path(args.output) if args.output else project/'dist'
                value=web_builder.build_project(source,project,output)
                if action == 'serve':
                    print(json.dumps(value,sort_keys=True));web_builder.serve_output(output,args.port);return 0
        elif args.command=='doctor':value={'version':__version__,'python':platform.python_version(),'architecture':platform.machine(),'vm_step_limit':VM_STEPS,'native':'disabled','hybrid':'experimental vm'}
        elif args.command=='verify-run':
            value=verify(json.loads(pathlib.Path(args.record).read_text(encoding='utf8')),
                         expected_rust_worker_sha256=args.expected_rust_worker_sha256)
        elif args.command=='qasm':
            source=read_source(args.source);output=quantum.to_qasm(parse_quantum(source));target=pathlib.Path(args.output)
            if target.resolve()==pathlib.Path(args.source).resolve():raise ValueError('output must differ from source')
            with target.open('x',encoding='utf8',newline='\n') as f:f.write(output)
            value={'status':'QASM_WRITTEN','output':str(target),'sha256':digest(output.encode('utf8'))}
        else:
            if args.memory_mib is not None and args.backend != 'auto':
                raise ValueError('--memory-mib requires --backend auto')
            if args.rust_worker is not None and args.backend != 'rust':
                raise ValueError('--rust-worker requires --backend rust')
            if args.rust_worker_sha256 is not None and args.backend != 'rust':
                raise ValueError('--rust-worker-sha256 requires --backend rust')
            if args.backend == 'rust':
                if args.mode != 'quantum' or not args.rust_worker:
                    raise ValueError('--backend rust requires --mode quantum and --rust-worker')
                if not args.rust_worker_sha256:
                    raise ValueError('--backend rust requires --rust-worker-sha256')
            elif args.backend != 'vm' and (args.backend != 'auto' or args.mode != 'quantum'):
                raise ValueError('native backends are disabled: containment unavailable')
            source=read_source(args.source)
            if args.backend == 'auto':
                from .auto import evaluate
                budget = 256 if args.memory_mib is None else args.memory_mib
                value = envelope(source, 'quantum', evaluate(source, budget))
            elif args.backend == 'rust':
                from . import rust_quantum
                value = envelope(source, 'quantum', rust_quantum.evaluate(
                    parse_quantum(source), args.rust_worker, args.rust_worker_sha256))
            elif args.mode=='quantum':value=envelope(source,'quantum',quantum.evaluate(parse_quantum(source)))
            elif args.mode=='hybrid':
                from . import hybrid
                value=envelope(source,'hybrid',hybrid.run(source,min(VM_STEPS, hybrid.MAX_VM_STEPS)))
            else:
                binary=vm.encode(*vm.compile_source(source));stats={};output=vm.run_vm(binary,max_steps=VM_STEPS,stats=stats)
                value=envelope(source,'classical',{'stdout':output,'vm_instruction_count':stats.get('instructions_executed'),'vm_step_limit':VM_STEPS},binary)
        encoded=json.dumps(value,sort_keys=True,ensure_ascii=True,allow_nan=False)
        if args.command=='run':
            if args.summary and not args.output:raise ValueError('--summary requires --output to preserve the complete record')
            if args.output:
                target=pathlib.Path(args.output)
                if target.resolve()==pathlib.Path(args.source).resolve():raise ValueError('output must differ from source')
                with target.open('x',encoding='utf8',newline='\n') as f:f.write(encoded+'\n')
            if args.summary:
                result=value['result'];print('Mode: '+args.mode+' | Backend: '+('Rust statevector simulator' if args.backend=='rust' else 'classical statevector simulator' if args.mode=='quantum' else 'SharkVM + classical statevector simulator' if args.mode=='hybrid' else 'SharkVM'))
                if args.mode=='hybrid':
                    print('Iterations: '+str(result.get('iterations_executed',1)))
                    for row in result.get('history',[]):print('  iteration '+str(row['iteration'])+': count='+str(row['zero_state_count'])+' theta='+str(row['theta']))
                elif args.mode=='classical':print('Output: '+repr(result.get('stdout','')))
                else:print('Qubits: '+str(result.get('qubits'))+' | Shots: '+str(result.get('shots')))
                print('Complete JSON record: '+str(args.output))
                return 1 if result.get('status') == 'RESOURCE_STOP' else 0
        print(encoded)
        return 1 if value.get('result', {}).get('status') == 'RESOURCE_STOP' else 0
    except (ValueError,RuntimeError,OSError,UnicodeError,TypeError,vm.SharkError) as exc:
        print('sharkbyte: '+type(exc).__name__+': '+str(exc),file=sys.stderr);return 1
