// Offline unit tests for the report renderer and interactive calculations.
// No browser or Node packages required.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const report = fs.readFileSync('Apple_Debate.html','utf8');
const json = report.split('id="data">')[1].split('</script>')[0];
const script = report.split('<script>')[1].split('</script>')[0];
function setup(payload){
  const nodes = {};
  function node(id){
    if(!nodes[id]){
      nodes[id] = {
        id, value:'', textContent:'', markup:'',
        get innerHTML(){return this.markup},
        set innerHTML(value){
          this.markup=value;
          for(const tag of value.matchAll(/<input [^>]*id="([^"]+)"[^>]*>/g)){
            node(tag[1]).value=tag[0].match(/value="([^"]+)"/)?.[1]||'';
          }
        },
        addEventListener(){},
        showModal(){this.open=true}
      };
    }
    return nodes[id];
  }
  const document={getElementById:node,addEventListener(k,f){this[k]=f}};
  node('data').textContent=JSON.stringify(payload);
  const window={};window.top=window;
  const app = vm.createContext({document,window});
  vm.runInContext(script,app);
  return {app,node,document};
}
const payload=JSON.parse(json);
const {app,node,document}=setup(payload);
assert.match(node('page').innerHTML,/Bull wins the debate by 3.5 points/);
assert.match(node('page').innerHTML,/Services can lift profit/);
vm.runInContext('round=1;show("Debate")',app);
assert.match(node('page').innerHTML,/Concession/);
document.click({target:{closest:()=>({dataset:{ref:'F8'}})}});
assert.equal(node('detail').open,true);
assert.match(node('content').innerHTML,/96\.169B/);
app.show('Scorecard');
assert.match(node('scores').innerHTML,/88.5/);
for (const k in payload.rubric) node('weight'+k).value='0';
app.rescore();
assert.match(node('scores').innerHTML,/nonzero/);
node('weightdiscipline').value='100';
app.rescore();
assert.match(node('scores').innerHTML,/Bear wins/);
assert.equal(payload.run.score.winner,'bull');
app.show('Financials');
assert.match(node('page').innerHTML,/Capital spending/);
app.show('Evidence');
node('query').value='Greater China';
app.filter();
assert.match(node('found').innerHTML,/Greater China sales/);
assert.doesNotMatch(node('found').innerHTML,/Gross margin/);
app.show('Stress test');
assert.equal(node('implied').textContent,'$123.216B');
node('growth').value=10; app.calc();
assert.equal(node('implied').textContent,'$135.538B');
assert.equal((node('matrix').innerHTML.match(/<td/g)||[]).length,25);
const partial=JSON.parse(json);
partial.run=null;partial.research.demo=false;
partial.research.prices=[['2024-01-02',52,50],['2024-01-03',55,51]];
partial.research.company='<img onerror=alert(5)>';
const review=setup(partial);
assert.match(review.node('page').innerHTML,/Market context/);
assert.doesNotMatch(review.node('summary').innerHTML,/<img/);
assert.doesNotMatch(review.node('nav').innerHTML,/Scorecard/);
partial.research.prices=[];
partial.research.evidence={T1:payload.research.evidence.T1};
const narrative=setup(partial);
assert.match(narrative.node('page').innerHTML,/Source records/);
console.log('Report tests passed: both rounds, citation details, scoring, filters, financials, stress test, HTML escaping, market-only and text-only modes.');
