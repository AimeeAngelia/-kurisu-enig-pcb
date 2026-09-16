/* Optional independent SVG roundtrip check. Requires Node.js and Sharp/librsvg.
 * PCB_ART_SHARP_PATH may point to an existing Sharp installation; no machine path is baked in.
 * Usage: node verify_svg.cjs generated.svg reference-binary.png new-report.json
 */
const fs=require('fs'),path=require('path'),crypto=require('crypto');
const sharp=require(process.env.PCB_ART_SHARP_PATH||'sharp');
async function main(){
 const [svgPath,pngPath,reportPath]=process.argv.slice(2);
 if(!svgPath||!pngPath||!reportPath)throw Error('Usage: generated.svg reference-binary.png new-report.json');
 if(fs.existsSync(reportPath))throw Error('Report exists; choose a new revision');
 const ref=await sharp(pngPath).flatten({background:'white'}).greyscale().raw().toBuffer({resolveWithObject:true});
 if(ref.data.some(v=>v!==0&&v!==255))throw Error('Reference must be strictly binary');
 let svg=fs.readFileSync(svgPath,'utf8'),found=false;
 svg=svg.replace(/<svg\b[^>]*>/,tag=>{
  found=true;tag=tag.replace(/\swidth\s*=\s*(["']).*?\1/,'').replace(/\sheight\s*=\s*(["']).*?\1/,'');
  return tag.slice(0,-1)+` width="${ref.info.width}" height="${ref.info.height}">`;
 });
 if(!found)throw Error('SVG root missing');
 const out=await sharp(Buffer.from(svg),{density:72}).flatten({background:'white'}).greyscale().raw().toBuffer({resolveWithObject:true});
 if(out.info.width!==ref.info.width||out.info.height!==ref.info.height)throw Error('Raster dimensions mismatch');
 let diff=0;for(let i=0;i<ref.data.length;i++)if((ref.data[i]<128)!==(out.data[i]<128))diff++;
 const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
 const report={svg_sha256:sha(svgPath),reference_sha256:sha(pngPath),renderer:'Sharp/librsvg',renderer_versions:sharp.versions,
  resolution_px:[ref.info.width,ref.info.height],binary_difference_pixels:diff,external_renderer_verified:diff===0,
  scope:'Binary image equivalence at source resolution, not CAD import or manufacturing verification.'};
 fs.mkdirSync(path.dirname(reportPath),{recursive:true});fs.writeFileSync(reportPath,JSON.stringify(report,null,2));
 console.log(JSON.stringify({binary_difference_pixels:diff,external_renderer_verified:diff===0}));
 if(diff)process.exitCode=2;
}
main().catch(e=>{console.error(e.message);process.exitCode=2});
