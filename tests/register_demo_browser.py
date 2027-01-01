"""Optional browser verification of all 384 precomputed demo states."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
def main():
    with sync_playwright() as p:
        import os
        browser=p.chromium.launch(executable_path=os.environ.get("ASOF_CHROMIUM_EXECUTABLE") or os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        for width in (1440,390,320):
            page=browser.new_page(viewport={"width":width,"height":900},device_scale_factor=1)
            errors=[]; remote=[]
            page.on("pageerror",lambda err:errors.append(str(err)))
            page.on("request",lambda req:remote.append(req.url) if req.url.startswith(("http://","https://")) else None)
            page.goto((ROOT/"docs/register.html").as_uri())
            assert page.locator("#value").inner_text()=="Answer: PASS"
            assert page.locator("#evidence").inner_text()=="Exact edition: FAIL"
            assert page.locator("#overall").inner_text()=="Overall: FAIL"
            page.select_option("#mode","clean")
            assert page.locator("#overall").inner_text()=="Overall: PASS"
            page.select_option("#mode","future")
            assert page.locator("#value").inner_text()=="Answer: PASS"
            assert page.locator("#evidence").inner_text()=="Exact edition: PASS"
            assert page.locator("#known").inner_text()=="No future input: FAIL"
            result=page.evaluate("""() => {
                const data=JSON.parse(document.querySelector('#register-data').textContent);
                let n=0; const $=id=>document.getElementById(id);
                function change(id,v){$(id).value=v;$(id).dispatchEvent(new Event('change',{bubbles:true}))}
                function expect(id,label,ok){if($(id).textContent!==label+': '+(ok?'PASS':'FAIL')) throw Error(id+' mismatch')}
                for(let i=0;i<data.cases.length;i++){
                    const c=data.cases[i];
                    change('event',c.query.fact.split('.')[0]);change('fact',c.query.fact);change('cutoff',String(i));
                    if($('cutoff').value!==String(i))throw Error('case selection failed');
                    for(const [mode,r] of Object.entries(c.modes)){
                        change('mode',mode);
                        for(const strong of [false,true]){
                            $('eligible').checked=strong;$('eligible').dispatchEvent(new Event('change'));
                            expect('value','Answer',r.value_ok);expect('evidence','Exact edition',r.evidence_ok);
                            expect('known','No future input',r.knowledge_ok);
                            if(strong)expect('fact-check','Only eligible edition',r.eligible_ok);
                            if($('fact-check').hidden===strong)throw Error('policy display mismatch');
                            expect('overall','Overall',strong?r.eligible_passed:r.known_passed);
                            const expected=data.summaries[mode][strong?'eligible':'known'];
                            if($('count-pass').textContent!==expected.passed+'/'+expected.total)throw Error('summary mismatch');
                            const cited=[...$('citation').querySelectorAll('a')].map(a=>a.textContent);
                            if(JSON.stringify(cited)!==JSON.stringify(r.response.source_ids.map(x=>x.split('#')[0])))throw Error('citation mismatch');
                            if(document.documentElement.scrollWidth>innerWidth+1)throw Error('horizontal overflow');
                            n++;
                        }
                    }
                }return n;
            }""")
            assert result==384 and not errors and not remote,(result,errors,remote)
            page.reload()
            page.screenshot(path=f"/tmp/asof-register-{width}.png",full_page=True)
            print(width,result,"states, no page errors, remote requests or horizontal overflow")
            page.close()
        browser.close()
if __name__=="__main__":
    main()
