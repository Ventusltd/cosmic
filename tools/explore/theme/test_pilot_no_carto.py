"""Independent provider-removal proof: run real pilot-modes.js in both mobile browsers."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
import pytest

@pytest.mark.parametrize("engine", ["chromium", "webkit"] if not os.getenv("DV_ENGINE") else [os.environ["DV_ENGINE"]])
def test_no_carto_modes(engine):
    src=Path(__file__).with_name("pilot-modes.js")
    with sync_playwright() as p:
        b=getattr(p,engine).launch()
        page=b.new_page(viewport={"width":390,"height":844},has_touch=True)
        page.set_content("<canvas id='pv' width='390' height='844'></canvas><footer id='credit'></footer>")
        page.evaluate("""() => {
          window.reg = {}; window.testHooks = {};
          window.PILOT = {registerMode:(n,m)=>reg[n]=m, on:()=>{}, onFrame:()=>{}, addLayer:()=>{},
          key:()=>{}, module:(n,m)=>{testHooks=m._test}, ready:()=>{}, mode:()=> 'map', credit:()=>{},
          offline:false, ground:()=>0, esc:s=>s, travelDetailReady:()=>true, reduced:true};
        }""")
        page.add_script_tag(path=str(src))
        result=page.evaluate("""() => {
          const c=document.createElement('canvas'); c.width=c.height=256; const g=c.getContext('2d');
          g.fillStyle='rgb(250,100,30)'; g.fillRect(0,0,256,256);
          const read=n=>Array.from(testHooks.toneImage(c,n).getContext('2d').getImageData(0,0,1,1).data);
          return {dark:read('map'),light:read('light'),source:testHooks.SRC.map.url,
          lightSource:testHooks.SRC.light.url,credit:reg.map.credit, modes:Object.keys(reg)};
        }""")
        assert result["source"]==result["lightSource"]
        assert "server.arcgisonline.com" in result["source"]
        assert "carto" not in result["source"].lower()
        assert result["modes"]==["map","light"]
        assert "Esri" in result["credit"]
        assert result["dark"][0]==result["dark"][1]==result["dark"][2]
        assert result["light"][0]==result["light"][1]==result["light"][2]
        assert 0<result["dark"][0]<result["light"][0]<255
        assert result["dark"][3]==result["light"][3]==255
        b.close()
