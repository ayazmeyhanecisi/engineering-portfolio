// Simülasyonda 1 tam çıkış + iniş -> 04-Dogrulama/yuruyus.json
// sure = ışığın %10'u geçtiği an - ayağın basamağa tam yerleştiği an (eksi: ışık ayak yerleşmeden yandı)
// yanlis = ayak üstünde değilken, son 400 ms'de de değilken ve havadaki ayağın hedefi de değilken "dolu" sayılan örnek
import fs from 'node:fs';
export default async ({ ev, open, H }) => {
  await open(true, 640, 400);
  const r = JSON.parse(await ev(`(()=>{const N=10,iz=[],bas=[],yandi=Array(N).fill(null),son=Array(N).fill(-1e9),uz=Array(N).fill(false);let yanlis=0,ornek=0;
   for(let k=0;k<33*68;k++){api.advance(.01);const t=S.t*1000,s=LSstate().s,yer=Array(N).fill(false);
     api.walk.feet.forEach(f=>{if(f.z>0)yer[Math.round(f.z/175)-1]=true});
     for(let i=0;i<N;i++){const p=s[i].pwm; if(p>409){if(yandi[i]===null)yandi[i]=t}else if(p===0)yandi[i]=null;
       if(yer[i]&&!uz[i])bas.push({i,t,y:null}); uz[i]=yer[i]; if(yer[i])son[i]=t;
       const b=bas.filter(q=>q.i===i).pop(); if(b&&b.y===null&&yandi[i]!==null)b.y=yandi[i];
       ornek++; if(s[i].occupied&&!yer[i]&&t-son[i]>400&&!PLANW(i))yanlis++}
     if(k%5===0)iz.push([Math.round(t),...s.slice(0,N).map(q=>q.pwm)])}
   return JSON.stringify({basma:bas.length,kacan:bas.filter(b=>b.y===null).length,yanlis,ornek,sure:bas.filter(b=>b.y!==null).map(b=>Math.round(b.y-b.t)),iz})})()`));
  r.sure_ort = r.sure.reduce((a, b) => a + b, 0) / r.sure.length; r.sure_maks = Math.max(...r.sure); fs.writeFileSync(H + '/../04-Dogrulama/yuruyus.json', JSON.stringify(r)); const { iz, ...q } = r; console.log(JSON.stringify(q), iz.length);
};
