// rapor görselleri -> 07-Render
export default async ({ ev, shot, open, view, H }) => {
  const D = H + '/../07-Render/'; await open(true, 1600, 1000); await ev("document.body.classList.add('cap');for(let i=0;i<620;i++)api.advance(.01)");
  const g = async (ad, js) => { await ev(js + ';api.size();api.draw()'); await shot(D + ad + '.png'); };
  await g('01-Genel-gece', "S.day=.13;api.setCam('genel')");
  await g('02-Fotograf-acisi', "S.day=.42;api.setCam('foto')");
  await g('03-Gunduz-kapali', "S.walk=false;for(let i=0;i<400;i++)api.advance(.01);S.day=.95;api.setCam('genel')");
  await g('04-Yalniz-4-basamak', "api.toggleStep(3);for(let i=0;i<120;i++)api.advance(.01);S.day=.13");
  await g('05-Sensor-yakin', "S.day=.45;api.toggleStep(3);api.toggleStep(2);for(let i=0;i<400;i++)api.advance(.01);S.cones=true;api.setCam('sensor')");
  await g('06-Beyin', "api.toggleStep(2);api.toggleStep(3);S.cones=false;S.day=.95;S.xray=true;api.xray();api.setCam('beyin')");
  await g('07-Kablolama', "S.day=.8;api.setCam('genel')");
  await g('08-Sensor-patlatilmis', `S.xray=false;api.xray();S.day=.95;api.surf.forEach(s=>s.mesh.visible=false);api.wires.visible=false;
    api.cad.forEach(o=>{const k=o.userData.k;o.visible=o.userData.s===3&&/Sensor|VL53|Screw_pod/i.test(k);if(/Lid/i.test(k))o.position.copy(api.V(0,-55,0));else if(/Tof|VL53|Board/i.test(k))o.position.copy(api.V(0,-26,0))});
    {const x=api.x0(2)+115,z=api.top(2);api.cam.position.copy(api.V(x-150,-150,z+95));api.ctl.target.copy(api.V(x,-15,z+24));api.cam.fov=34;api.cam.updateProjectionMatrix();api.ctl.update()}`);
};
