// Run from the checkout after npm ci --prefix ./src. No runtime network requests.
const path=require('node:path'),fs=require('node:fs')
const root=path.dirname(__dirname)
const deps=path.join(fs.existsSync(path.join(__dirname,'node_modules/esbuild'))?__dirname:path.join(root,'.deps'),'node_modules')
const esbuild=require(path.join(deps,'esbuild'))
const thirdParty=new Set()

// The outline pass and compositor share a packed texture format. Load them as
// a pair, alongside 4.8's occlusion shaders, only for Mol*'s Canvas3D passes.
const shaderDir=path.join(__dirname,'molstar-4.8')
const passDir=path.join(deps,'molstar/lib/mol-canvas3d/passes')
const shaders=['outlines','postprocessing','ssao','ssao-blur'].map(name=>name+'.frag.js')
const proteinViewerShaders={
  name:'protein-viewer-shaders',
  setup(build){
    // Only the VolSeg extension uses the adapter. Its own upstream import
    // continues to resolve to Mol*'s real API implementation.
    build.onResolve({filter:/^\.\/volseg-api\/api\.js$/},args=>{
      if(path.basename(path.dirname(args.importer))==='volumes-and-segmentations')
        return {path:path.join(__dirname,'volseg_api.js')}
    })
    // The bundled demo is 1CRN. Align Mol*'s editable PDB, density and
    // tunnel examples without writing to node_modules or triggering a fetch.
    const examples=new Set(['mol-plugin-state/actions/structure.js','mol-plugin-state/actions/volume.js',
      'extensions/sb-ncbr/tunnels/actions.js'].map(file=>path.join(deps,'molstar/lib',file)))
    build.onLoad({filter:/[.]js$/},args=>{
      if(!examples.has(args.path))return
      const src=fs.readFileSync(args.path,'utf8')
      return {contents:src.replaceAll("PD.Text('1tqn',","PD.Text('1CRN',"),loader:'js'}
    })
    build.onResolve({filter:/^\.\.\/\.\.\/mol-gl\/shader\/[^/]+\.frag\.js$/},args=>{
      const file=path.basename(args.path)
      if(path.dirname(args.importer)===passDir&&shaders.includes(file))return {path:path.join(shaderDir,file)}
    })
  }
}

async function compile(entry,bundle){
  const engine=entry==='mol_engine'
  const result=await esbuild.build({entryPoints:[path.join(__dirname,entry+'.js')],absWorkingDir:root,
    outfile:bundle+'.js',bundle:true,minify:true,platform:'browser',metafile:true,write:false,
    alias:{'h264-mp4-encoder':path.join(deps,'h264-mp4-encoder/embuild/dist/h264-mp4-encoder.web.js')},
    plugins:engine?[proteinViewerShaders]:[],
    loader:{'.cvsx':'binary','.css':'text','.jpg':'dataurl'},legalComments:'inline',nodePaths:[deps],define:{'process.env.NODE_ENV':'"production"'}})
  if(engine){
    const inputs=new Set(Object.keys(result.metafile.inputs).map(name=>path.resolve(root,name)))
    for(const file of shaders){
      if(!inputs.has(path.join(shaderDir,file)))throw Error('Missing Mol* 4.8 shader: '+file)
    }
  }
  for(const file of result.outputFiles)fs.writeFileSync(file.path,file.contents)
  for(const name of Object.keys(result.metafile.inputs)){
    if(!name.includes('node_modules/'))continue
    let dir=path.dirname(path.resolve(root,name))
    while(dir!==root&&!fs.existsSync(path.join(dir,'package.json')))dir=path.dirname(dir)
    if(dir!==root)thirdParty.add(dir)
  }
}
function add(name){
  const dir=path.join(deps,name)
  if(!fs.existsSync(path.join(dir,'package.json'))||thirdParty.has(dir))return
  thirdParty.add(dir)
  for(const dep of Object.keys(require(path.join(dir,'package.json')).dependencies||{}))add(dep)
}
async function build(){
  await compile('mol_engine','mol_engine')
  await compile('charts','data_charts')
  for(const pkg of ['react','react-dom','d3','rxjs','react-transition-group','@d3fc/d3fc-sample','array-move','@rcsb/rcsb-saguaro','fflate','echarts','molstar','zrender'])add(pkg)
  let output='BioDesk 2.1.1 · Browser libraries\n\n'
  for(const dir of [...thirdParty].sort()){
    const pkg=require(path.join(dir,'package.json'))
    if(!pkg.name)continue
    output+='\n'+pkg.name+' '+pkg.version+' · '+pkg.license+'\n'
    for(const file of fs.readdirSync(dir).filter(s=>/^(LICENSE|NOTICE|COPYING)(\..*)?$/i.test(s))){
      if(fs.statSync(path.join(dir,file)).isFile())output+=fs.readFileSync(path.join(dir,file),'utf8')+'\n'
    }
  }
  output+='\nMol* 4.8.0 · MIT · outline, postprocessing, SSAO and SSAO blur shaders\n'
  output+='Copyright (c) 2019-2024 Mol* contributors. Bloom integration from Mol* 5.14.0.\n'
  output+=fs.readFileSync(path.join(shaderDir,'LICENSE'),'utf8')
  output+='\nMol* Volumes & Segmentations · EMD-1832 sample, EMDB, via Mol* VS Toolkit\n'
  output+='https://github.com/molstar/molstar-volseg/blob/2c677ab0f1b7b7d27f292e0bd209de83e732d216/vs_toolkit/sample_cvsx/emd-1832.cvsx\n'
  fs.writeFileSync(path.join(root,'ThirdParty.txt'),output)
  console.log('Bundled both local engines and collected notices from',thirdParty.size,'directories.')
}
build().catch(error=>{console.error(error);process.exitCode=1})
