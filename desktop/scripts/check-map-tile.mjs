// Read a single, in-memory public trial tile. Only emit aggregate counts.
import {VectorTile} from '@mapbox/vector-tile'
import {PbfReader} from 'pbf'
const parts=[]
for await (const part of process.stdin)parts.push(part)
const tile=new VectorTile(new PbfReader(Buffer.concat(parts)))
const result={}
for(const key of ['transportation','building','place','poi','water','landuse','transportation_name']){
  const layer=tile.layers[key]
  if(!layer)continue
  if(layer.length>50000)throw Error('invalid layer')
  result[key]=layer.length
  for(let j=0;j<layer.length;j++){
    const feature=layer.feature(j)
    if(!feature.loadGeometry().length||!feature.extent)throw Error('invalid geometry')
  }
}
if(!result.transportation)throw Error('no streets')
console.log(JSON.stringify(result))
