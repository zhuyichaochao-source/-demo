// Run from the checkout after npm ci --prefix ./src. No runtime network requests.
const path=require('node:path'),fs=require('node:fs')
const root=path.dirname(__dirname)
const deps=path.join(fs.existsSync(path.join(__dirname,'node_modules/esbuild'))?__dirname:path.join(root,'.deps'),'node_modules')
const esbuild=require(path.join(deps,'esbuild'))
const thirdParty=new Set()
for (const [entry,bundle] of [['mol_engine','mol_engine'],['charts','data_charts']]){
  const result=esbuild.buildSync({entryPoints:[path.join(__dirname,entry+'.js')],absWorkingDir:root,
    outfile:bundle+'.js',bundle:true,minify:true,platform:'browser',metafile:true,
    legalComments:'inline',nodePaths:[deps],define:{'process.env.NODE_ENV':'"production"'}})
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
for(const pkg of ['react','react-dom','d3','rxjs','react-transition-group','@d3fc/d3fc-sample','array-move','@rcsb/rcsb-saguaro','fflate','echarts','molstar','zrender'])add(pkg)
let output='BioDesk 2.0.0 · Browser libraries\n\n'
for(const dir of [...thirdParty].sort()){
  const pkg=require(path.join(dir,'package.json'))
  if(!pkg.name)continue
  output+='\n'+pkg.name+' '+pkg.version+' · '+pkg.license+'\n'
  for(const file of fs.readdirSync(dir).filter(s=>/^(LICENSE|NOTICE|COPYING)(\..*)?$/i.test(s))){
    if(fs.statSync(path.join(dir,file)).isFile())output+=fs.readFileSync(path.join(dir,file),'utf8')+'\n'
  }
}
fs.writeFileSync(path.join(root,'ThirdParty.txt'),output)
console.log('Bundled both local engines and collected notices from',thirdParty.size,'directories.')
