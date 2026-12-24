(() => {
'use strict';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const accountLinks=$$('.nav-tools>a[data-account-entry],.mobile-nav>a[data-account-entry]');
accountLinks.forEach(link=>{link.textContent=document.documentElement.lang==='en'?'Sign in':'登录';link.href='pages/auth'+(document.documentElement.lang==='en'?'-en':'')+'.html?return='+encodeURIComponent(location.pathname+location.search+location.hash);});
if(accountLinks.length)fetch('/api/auth/session',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(8000)}).then(async response=>{
 if(!response.ok||!response.headers.get('content-type')?.includes('application/json'))throw Error('ACCOUNT_SERVICE_UNAVAILABLE');
 const session=await response.json(),en=document.documentElement.lang==='en';
 if(typeof session.authenticated!=='boolean'||(session.authenticated&&!session.user?.id))throw Error('INVALID_SESSION');
 window.sageSession=session;window.dispatchEvent(new CustomEvent('sage:session',{detail:session}));
 accountLinks.forEach(link=>{link.textContent=session.authenticated?(session.user.display_name||session.user.masked_identifier||(en?'My account':'我的账户')):(en?'Sign in':'登录');link.href=session.authenticated?'pages/profile'+(en?'-en':'')+'.html':'pages/auth'+(en?'-en':'')+'.html?return='+encodeURIComponent(location.pathname+location.search+location.hash);});
}).catch(()=>accountLinks.forEach(link=>{link.title=document.documentElement.lang==='en'?'Account service is unavailable':'暂时无法读取账户状态';}));
const en=document.documentElement.lang==='en';
const data=window.SAGE_CATALOG;
if(!data){throw new Error(en?'Workflow data failed to load':'场景资料未加载');}


const scenes=data.scenes,people=new Map(data.people.map(p=>[p.id,p]));
const stage=$('#scene-stage'),motion=matchMedia('(prefers-reduced-motion: reduce)');
let current=1,batch=0,hovered=false,visible=false;
const sourceLabel=en?'Original 10 business scenarios':'10 大经营场景原文';
const homeRoles={"existing-gmv-growth":{"owner":"dtc-store-operations-conversion","scope":["scenario-orchestration-exception-coordination","business-analysis-decision-support","demand-forecast-replenishment-planning","inventory-product-lifecycle","amazon-business-operations","amazon-product-search-operations","dtc-store-operations-conversion","other-platforms-new-market-operations","retail-channels-b2b-development","pricing-promotion-assortment","store-account-health-policy","localization-market-adaptation","content-creative-planning","visual-video-creative-production","performance-advertising","growth-experiments-incrementality","gmv-settlement-accounting-reconciliation","business-finance-treasury","business-definitions-master-data"],"workflow":[{"label":"建单与口径","lead":["dtc-store-operations-conversion"],"contributors":["business-analysis-decision-support","business-definitions-master-data"],"assurance":[]},{"label":"渠道与增长诊断","lead":["dtc-store-operations-conversion"],"contributors":["amazon-business-operations","amazon-product-search-operations","other-platforms-new-market-operations","retail-channels-b2b-development","pricing-promotion-assortment","content-creative-planning","performance-advertising","growth-experiments-incrementality"],"assurance":[]},{"label":"供需可行性","lead":["demand-forecast-replenishment-planning"],"contributors":["inventory-product-lifecycle","performance-advertising","business-finance-treasury"],"assurance":[]},{"label":"行动包装配","lead":["dtc-store-operations-conversion"],"contributors":["store-account-health-policy","localization-market-adaptation","visual-video-creative-production","gmv-settlement-accounting-reconciliation"],"assurance":[]},{"label":"结果复核","lead":["business-analysis-decision-support"],"contributors":["scenario-orchestration-exception-coordination"],"assurance":["business-finance-treasury"]}],"source":sourceLabel},"new-product-evidence-validation":{"owner":"product-portfolio-new-product-incubation","scope":["business-goals-resource-planning","scenario-orchestration-exception-coordination","consumer-needs-voc-research","market-competition-opportunity-research","product-portfolio-new-product-incubation","product-definition-business-case","industrial-design-user-experience","hardware-structure-materials-engineering","software-algorithm-app-ecosystem","product-validation-rd-projects","oem-supplier-development-collaboration","production-collaboration-quality-control","amazon-business-operations","other-platforms-new-market-operations","localization-market-adaptation","brand-strategy-communications","content-creative-planning","visual-video-creative-production","creator-affiliate-partnerships","growth-experiments-incrementality","experience-insights-quality-feedback","customer-education-membership-community","business-finance-treasury","legal-intellectual-property","product-compliance-privacy","knowledge-skills-playbook-governance"],"workflow":[{"label":"机会证据","lead":["consumer-needs-voc-research"],"contributors":["market-competition-opportunity-research","experience-insights-quality-feedback","customer-education-membership-community"],"assurance":[]},{"label":"产品定义","lead":["product-portfolio-new-product-incubation"],"contributors":["product-definition-business-case","industrial-design-user-experience","product-validation-rd-projects"],"assurance":[]},{"label":"质量与供应验证","lead":["hardware-structure-materials-engineering"],"contributors":["software-algorithm-app-ecosystem","oem-supplier-development-collaboration","production-collaboration-quality-control"],"assurance":["product-compliance-privacy"]},{"label":"上市实验","lead":["amazon-business-operations"],"contributors":["other-platforms-new-market-operations","localization-market-adaptation","brand-strategy-communications","content-creative-planning","visual-video-creative-production","creator-affiliate-partnerships","growth-experiments-incrementality"],"assurance":["legal-intellectual-property"]},{"label":"投资组合裁决","lead":["product-portfolio-new-product-incubation"],"contributors":["business-goals-resource-planning","scenario-orchestration-exception-coordination","business-finance-treasury","knowledge-skills-playbook-governance"],"assurance":["product-compliance-privacy"]}],"source":sourceLabel},"supply-replenishment-delivery":{"owner":"demand-forecast-replenishment-planning","scope":["scenario-orchestration-exception-coordination","oem-supplier-development-collaboration","procurement-contract-fulfillment","demand-forecast-replenishment-planning","inventory-product-lifecycle","production-collaboration-quality-control","cross-border-logistics-customs","warehouse-fulfillment-returns","amazon-business-operations","pricing-promotion-assortment","gmv-settlement-accounting-reconciliation","business-finance-treasury","tax-cross-border-entity-collaboration"],"workflow":[{"label":"需求基线","lead":["demand-forecast-replenishment-planning"],"contributors":["amazon-business-operations","pricing-promotion-assortment","business-finance-treasury"],"assurance":[]},{"label":"供应与资金约束","lead":["oem-supplier-development-collaboration"],"contributors":["procurement-contract-fulfillment","tax-cross-border-entity-collaboration"],"assurance":[]},{"label":"计划求解","lead":["demand-forecast-replenishment-planning"],"contributors":["inventory-product-lifecycle","production-collaboration-quality-control"],"assurance":[]},{"label":"履约执行","lead":["cross-border-logistics-customs"],"contributors":["warehouse-fulfillment-returns"],"assurance":[]},{"label":"经营核对","lead":["gmv-settlement-accounting-reconciliation"],"contributors":["scenario-orchestration-exception-coordination"],"assurance":["tax-cross-border-entity-collaboration"]}],"source":sourceLabel},"market-entry-compliant-launch":{"owner":"other-platforms-new-market-operations","scope":["scenario-orchestration-exception-coordination","market-competition-opportunity-research","product-definition-business-case","cross-border-logistics-customs","amazon-business-operations","amazon-product-search-operations","dtc-store-operations-conversion","other-platforms-new-market-operations","retail-channels-b2b-development","store-account-health-policy","localization-market-adaptation","brand-strategy-communications","content-creative-planning","visual-video-creative-production","creator-affiliate-partnerships","presales-service-buying-guidance","tax-cross-border-entity-collaboration","legal-intellectual-property","product-compliance-privacy","information-security-access-control"],"workflow":[{"label":"机会与范围","lead":["other-platforms-new-market-operations"],"contributors":["market-competition-opportunity-research","amazon-business-operations","amazon-product-search-operations","retail-channels-b2b-development","brand-strategy-communications"],"assurance":[]},{"label":"产品和内容准备","lead":["product-definition-business-case"],"contributors":["cross-border-logistics-customs","localization-market-adaptation","content-creative-planning","visual-video-creative-production"],"assurance":["product-compliance-privacy"]},{"label":"渠道发布设计","lead":["dtc-store-operations-conversion"],"contributors":["store-account-health-policy","creator-affiliate-partnerships","presales-service-buying-guidance"],"assurance":["legal-intellectual-property","information-security-access-control"]},{"label":"上线与核对","lead":["other-platforms-new-market-operations"],"contributors":["scenario-orchestration-exception-coordination"],"assurance":["tax-cross-border-entity-collaboration","product-compliance-privacy"]},{"label":"首周期复盘","lead":["amazon-business-operations"],"contributors":["retail-channels-b2b-development","brand-strategy-communications"],"assurance":["information-security-access-control"]}],"source":sourceLabel},"customer-journey-repeat-purchase":{"owner":"crm-retention-repeat-purchase","scope":["scenario-orchestration-exception-coordination","consumer-needs-voc-research","warehouse-fulfillment-returns","dtc-store-operations-conversion","localization-market-adaptation","brand-strategy-communications","crm-retention-repeat-purchase","growth-experiments-incrementality","presales-service-buying-guidance","after-sales-complaints-remediation","experience-insights-quality-feedback","customer-education-membership-community","gmv-settlement-accounting-reconciliation","product-compliance-privacy"],"workflow":[{"label":"事件汇聚","lead":["presales-service-buying-guidance"],"contributors":["after-sales-complaints-remediation","experience-insights-quality-feedback","customer-education-membership-community"],"assurance":[]},{"label":"问题诊断","lead":["crm-retention-repeat-purchase"],"contributors":["consumer-needs-voc-research","warehouse-fulfillment-returns","growth-experiments-incrementality"],"assurance":[]},{"label":"跨域修复","lead":["dtc-store-operations-conversion"],"contributors":["localization-market-adaptation","brand-strategy-communications","gmv-settlement-accounting-reconciliation"],"assurance":["product-compliance-privacy"]},{"label":"触达执行","lead":["crm-retention-repeat-purchase"],"contributors":["growth-experiments-incrementality","customer-education-membership-community"],"assurance":[]},{"label":"结果复核","lead":["experience-insights-quality-feedback"],"contributors":["scenario-orchestration-exception-coordination","presales-service-buying-guidance"],"assurance":["product-compliance-privacy"]}],"source":sourceLabel},"requirements-to-data-tools":{"owner":"system-integration-business-tools","scope":["scenario-orchestration-exception-coordination","business-analysis-decision-support","amazon-business-operations","dtc-store-operations-conversion","gmv-settlement-accounting-reconciliation","product-compliance-privacy","business-definitions-master-data","data-engineering-quality","system-integration-business-tools","knowledge-skills-playbook-governance","agent-platform-reliability","information-security-access-control"],"workflow":[{"label":"业务定义","lead":["system-integration-business-tools"],"contributors":["scenario-orchestration-exception-coordination","business-analysis-decision-support","amazon-business-operations","dtc-store-operations-conversion"],"assurance":[]},{"label":"数据设计","lead":["business-definitions-master-data"],"contributors":["gmv-settlement-accounting-reconciliation","product-compliance-privacy","data-engineering-quality"],"assurance":[]},{"label":"工具实现","lead":["data-engineering-quality"],"contributors":["system-integration-business-tools","knowledge-skills-playbook-governance"],"assurance":[]},{"label":"门禁发布","lead":["system-integration-business-tools"],"contributors":["agent-platform-reliability"],"assurance":["information-security-access-control","product-compliance-privacy"]},{"label":"价值复盘","lead":["amazon-business-operations"],"contributors":["business-analysis-decision-support","business-definitions-master-data"],"assurance":["information-security-access-control"]}],"source":sourceLabel},"quality-account-incidents":{"owner":"production-collaboration-quality-control","scope":["scenario-orchestration-exception-coordination","internal-control-audit-independent-review","hardware-structure-materials-engineering","software-algorithm-app-ecosystem","product-validation-rd-projects","oem-supplier-development-collaboration","inventory-product-lifecycle","production-collaboration-quality-control","warehouse-fulfillment-returns","amazon-business-operations","store-account-health-policy","brand-strategy-communications","presales-service-buying-guidance","after-sales-complaints-remediation","experience-insights-quality-feedback","business-finance-treasury","legal-intellectual-property","product-compliance-privacy","information-security-access-control"],"workflow":[{"label":"信号验证","lead":["production-collaboration-quality-control"],"contributors":["hardware-structure-materials-engineering","software-algorithm-app-ecosystem","product-validation-rd-projects","presales-service-buying-guidance"],"assurance":["information-security-access-control"]},{"label":"最小保护","lead":["scenario-orchestration-exception-coordination"],"contributors":["internal-control-audit-independent-review","product-compliance-privacy","information-security-access-control"],"assurance":[]},{"label":"事件处置","lead":["production-collaboration-quality-control"],"contributors":["oem-supplier-development-collaboration","inventory-product-lifecycle","warehouse-fulfillment-returns","amazon-business-operations","store-account-health-policy","brand-strategy-communications","after-sales-complaints-remediation"],"assurance":["legal-intellectual-property","product-compliance-privacy"]},{"label":"根因复核","lead":["experience-insights-quality-feedback"],"contributors":["presales-service-buying-guidance","after-sales-complaints-remediation","business-finance-treasury"],"assurance":["internal-control-audit-independent-review"]},{"label":"恢复裁决","lead":["production-collaboration-quality-control"],"contributors":["scenario-orchestration-exception-coordination","legal-intellectual-property","product-compliance-privacy","information-security-access-control"],"assurance":["internal-control-audit-independent-review"]}],"source":sourceLabel},"business-review-capability-update":{"owner":"business-goals-resource-planning","scope":["business-goals-resource-planning","scenario-orchestration-exception-coordination","business-analysis-decision-support","organization-capability-people-ops","internal-control-audit-independent-review","product-portfolio-new-product-incubation","amazon-business-operations","brand-strategy-communications","growth-experiments-incrementality","gmv-settlement-accounting-reconciliation","business-finance-treasury","tax-cross-border-entity-collaboration","legal-intellectual-property","business-definitions-master-data","knowledge-skills-playbook-governance","agent-platform-reliability","information-security-access-control"],"workflow":[{"label":"经营事实","lead":["business-analysis-decision-support"],"contributors":["amazon-business-operations","brand-strategy-communications","growth-experiments-incrementality","gmv-settlement-accounting-reconciliation","business-definitions-master-data"],"assurance":[]},{"label":"风险与财务复核","lead":["business-goals-resource-planning"],"contributors":["business-finance-treasury","tax-cross-border-entity-collaboration","legal-intellectual-property"],"assurance":["internal-control-audit-independent-review"]},{"label":"能力诊断","lead":["organization-capability-people-ops"],"contributors":["product-portfolio-new-product-incubation","knowledge-skills-playbook-governance","agent-platform-reliability"],"assurance":[]},{"label":"变更发布","lead":["knowledge-skills-playbook-governance"],"contributors":["scenario-orchestration-exception-coordination","agent-platform-reliability","information-security-access-control"],"assurance":["internal-control-audit-independent-review"]},{"label":"周期裁决","lead":["business-goals-resource-planning"],"contributors":["business-analysis-decision-support","business-finance-treasury","business-definitions-master-data"],"assurance":["internal-control-audit-independent-review","information-security-access-control"]}],"source":sourceLabel}};
const sceneNotes=[['先找增长的突破口。','把增长约束，变成行动。'],['从真实需求出发。','让新品想法，有据可依。'],['补多少，何时到？','让补货计划接上交付。'],['先看清市场的门槛。','准备齐了，再迈出去。'],['沿着客户的脚步看。','找到体验中断的地方。'],['先把业务问题说清。','让数据成为趁手的工具。'],['先控制影响范围。','恢复之后，还要复核。'],['一起回看这一轮。','把经验带进下一轮。'],['从这家店的现状开始。','先诊断，再决定怎么改。'],['先筑品牌护城河。','让声量沉淀为自然复购。']];
if(en){const notesEn=[['Find the next growth opportunity.','Turn constraints into an action plan.'],['Start with real customer needs.','Build new products on evidence.'],['How much stock, and when?','Connect replenishment to delivery.'],['Understand the market requirements.','Get ready before entering.'],['Follow the customer journey.','Find where the experience breaks.'],['Define the business problem first.','Make data useful in daily work.'],['Contain the impact first.','Verify recovery before moving on.'],['Review the cycle together.','Carry the learning forward.'],['Start with the store as it is.','Diagnose first. Then decide.'],['Build a brand moat first.','Turn brand awareness into organic repeat purchases.']];notesEn.forEach((note,i)=>{sceneNotes[i][0]=note[0];sceneNotes[i][1]=note[1];});}
function workflow(scene){const wf=homeRoles[scene.id]?.workflow;if(wf)return en?wf.map((step,i)=>({...step,label:scene.team[i]?.label||step.label})):wf;return scene.team.map(t=>({...t,lead:[t.lead]}))}
function members(step){return [...new Set([...step.lead,...step.contributors,...step.assurance])]}
addEventListener('load',()=>(window.requestIdleCallback||setTimeout)(()=>{for(const id of new Set(scenes.flatMap(s=>workflow(s).flatMap(members)))){const img=new Image();img.decoding='async';img.src=people.get(id).avatar;}}),{once:true});
function paint(){
 const scene=scenes[current],steps=workflow(scene),step=steps[batch],ids=members(step);
 $('#scene-title').textContent=scene.title;$('#relay-title').textContent=step.label;
 const list=$('#relay-people');list.replaceChildren();list.style.setProperty('--member-count',ids.length);list.scrollLeft=0;
 ids.forEach(id=>{const p=people.get(id),card=document.createElement('div'),img=document.createElement('img'),name=document.createElement('strong'),role=document.createElement('span');card.className='relay-person';img.src=p.avatar;img.alt=p.name;img.width=64;img.height=64;name.textContent=p.name+' · '+(step.lead.includes(id)?(en?'Lead':'牵头'):step.assurance.includes(id)?(en?'Assurance':'保障'):(en?'Contributor':'协作'));role.textContent=p.role;card.append(img,name,role);list.append(card)});
 $('#relay-delivery').textContent=scene.team[batch].accept;
 $('#relay-next').textContent=batch<steps.length-1?(en?'Hand off to: ':'交接给：')+steps[batch+1].label:(en?'Final deliverable: ':'汇总交付：')+scene.output;
 $('#output-one').textContent=step.label+(en?' deliverable':'成果');$('#output-two').textContent=scene.output;
 $('#note-left').textContent=sceneNotes[current][0];$('#note-right').textContent=sceneNotes[current][1];
 list.getAnimations().forEach(a=>a.cancel());if(!motion.matches)list.animate([{opacity:.15,transform:'translateX(12px)'},{opacity:1,transform:'translateX(0)'}],{duration:350,easing:'ease-out'});
}
function advance(direction){batch+=direction;if(batch>=workflow(scenes[current]).length){current=(current+1)%scenes.length;batch=0}else if(batch<0){current=(current-1+scenes.length)%scenes.length;batch=workflow(scenes[current]).length-1}paint()}
$('#next').addEventListener('click',()=>{current=(current+1)%scenes.length;batch=0;paint()});
stage.addEventListener('mouseenter',()=>hovered=true);stage.addEventListener('mouseleave',()=>hovered=false);
new IntersectionObserver(entries=>visible=entries[0].isIntersecting,{threshold:.15}).observe(stage);
const timer=setInterval(()=>{if(visible&&!hovered&&!stage.contains(document.activeElement)&&!document.hidden&&!motion.matches)advance(1)},3000);
window.addEventListener('pagehide',event=>{if(!event.persisted)clearInterval(timer)});paint();
const assurance={
 evidence:{title:'每个判断，都能回到依据。',body:'保留来源、对象与分析范围。将支持、反证和待验证假设分开，而不是只交付一个答案。',left:'研究产物',rows:['消费者反馈 · 来源','多维标签 · 分析范围','支持与反证 · 判断依据'],gate:'独立复核',right:'可追溯的结论',detail:'产物版本与接受标准',state:'证据不足时，先补证',icon:'document'},
 permission:{title:'能提出建议，不等于能执行。',body:'明确组织、店铺与操作对象。权限和积分预算在模型之外校验，需要人确认的动作不会被自动略过。',left:'待执行方案',rows:['店铺与商品 · 操作对象','读取或写入 · 权限范围','预计与最高消耗 · 积分预算'],gate:'权限校验',right:'有边界的行动',detail:'按授权范围执行',state:'未获授权，不执行',icon:'lock'},
 receipt:{title:'有回执，才有完成的依据。',body:'对照实际回执判断完成、失败或未知。保留已有成果与错误位置，不把“已发起”当作“已完成”。',left:'任务与产物',rows:['已接受产物 · 版本','执行请求 · 具体对象','实际回执 · 对照核验'],gate:'回执核验',right:'可核验的结果',detail:'完成 / 失败 / 未知',state:'状态未知，先核查',icon:'receipt'}
};
if(en){Object.assign(assurance.evidence,{title:'Every decision leads back to its evidence.',body:'Preserve sources, subjects and analytical scope. Separate supporting evidence, counterevidence and untested assumptions—not just an answer.',left:'Research deliverable',rows:['Customer feedback · Sources','Multidimensional tags · Analytical scope','Supporting and opposing evidence · Decision basis'],gate:'Independent review',right:'Traceable conclusions',detail:'Deliverable versions and acceptance criteria',state:'Insufficient evidence? Gather more first.',icon:'document'});Object.assign(assurance.permission,{title:'A recommendation is not permission to act.',body:'Define the organization, store and target of each action. Permissions and credit budgets are checked outside the model. Required human approvals cannot be skipped.',left:'Proposed action plan',rows:['Store and products · Action targets','Read or write · Permission scope','Estimated and maximum use · Credit budget'],gate:'Permission check',right:'Bounded execution',detail:'Act only within the authorized scope',state:'No authorization. No execution.',icon:'lock'});Object.assign(assurance.receipt,{title:'Completion needs a verified execution record.',body:'Use actual execution records to distinguish completed, failed and unknown states. Preserve existing work and error details. Initiated does not mean completed.',left:'Tasks and deliverables',rows:['Accepted deliverables · Versions','Execution requests · Specific targets','Execution records · Verification'],gate:'Execution verification',right:'Verifiable results',detail:'Completed / Failed / Unknown',state:'Unknown status? Verify before proceeding.',icon:'receipt'});}
function paintAssurance(key){
 const a=assurance[key];$$('[data-assurance]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.assurance===key)));
 $('#assurance-work').innerHTML='<div class="assurance-copy"><h3>'+a.title+'</h3><p>'+a.body+'</p><span class="assurance-boundary">'+(en?'Product design illustration':'产品机制示意')+'</span></div><div class="assurance-diagram"><div class="evidence-sheet"><div class="sheet-head"><svg viewBox="0 0 24 28" aria-hidden="true"><path d="M4 2h11l5 5v19H4zM15 2v6h5M8 14h8M8 19h6"/></svg><strong>'+a.left+'</strong></div>'+a.rows.map((r,i)=>'<div class="evidence-row"><span class="evidence-pin"></span>'+r+'</div>').join('')+'</div><div class="assurance-gate"><span class="gate-line"></span><div class="gate-symbol"><svg viewBox="0 0 40 44" aria-hidden="true"><path d="M20 3 5 9v12c0 10 15 19 15 19s15-9 15-19V9z"/><path d="m12 20 6 6 12-13"/></svg></div><strong>'+a.gate+'</strong></div><div class="assurance-result"><strong>'+a.right+'</strong><span>'+a.detail+'</span><p>'+a.state+'</p></div></div>';
}
$$('[data-assurance]').forEach(b=>b.addEventListener('click',()=>paintAssurance(b.dataset.assurance)));paintAssurance('evidence');
})();

(()=>{const $=s=>document.querySelector(s);const D={chains:window.SAGE_CATALOG.scenes};const v1={reduced:matchMedia('(prefers-reduced-motion: reduce)').matches,globePaused:false,globeTime:3,globeFrame:0,globeOptIn:false};
function readGlobeMaterial(){
 const raw=getComputedStyle(document.body).getPropertyValue('--accent').trim();
 let accent=[.239,.337,.431];
 if(/^#[0-9a-f]{6}$/i.test(raw))accent=[1,3,5].map(i=>parseInt(raw.slice(i,i+2),16)/255);
 else if(/^#[0-9a-f]{3}$/i.test(raw))accent=[1,2,3].map(i=>parseInt(raw[i]+raw[i],16)/255);
 else {const rgb=raw.match(/^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/i);if(rgb)accent=rgb.slice(1,4).map(x=>Math.min(1,Number(x)/255));}
 const light=document.body.dataset.theme==='light',titanium=true;
 return {light,titanium,accent,key:[light,titanium,...accent].join(':')};
}
function initEarth(){
 const en=document.documentElement.lang==='en';
 const globeRoles=window.SAGE_CATALOG.people;
 const canvas=$('#earth-canvas'),stage=$('#globe-stage'),gl=canvas.getContext('webgl',{alpha:true,antialias:true,premultipliedAlpha:false});
 const textureImage=new Image();textureImage.src='assets/earth-texture.webp';
 const goalLabels=[0,1,2].map((_,j)=>{const b=document.createElement('div');b.className='orbit-goal';b.innerHTML='<span class="signal-point" aria-hidden="true"></span><span class="orbit-text"><b></b><small class="orbit-kind"></small></span>';$('#orbit-goals').append(b);return b;});
 let material=readGlobeMaterial();
 let render=()=>{},ready=false,globeInView=true,last=0,lastDraw=0,lastTextureTime=-1,lastWidth=0;

 if(gl){
  const compile=(type,source)=>{const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(s));return s;};
  try{
   const p=gl.createProgram();gl.attachShader(p,compile(gl.VERTEX_SHADER,'attribute vec2 a;void main(){gl_Position=vec4(a,0.0,1.0);}'));
   gl.attachShader(p,compile(gl.FRAGMENT_SHADER,`precision mediump float;
uniform vec2 size;
uniform float angle;
uniform float daylight;
uniform float titanium;
uniform vec3 accent;
uniform sampler2D earth;
void main(){
 vec2 p=(gl_FragCoord.xy-size*.5)/(min(size.x,size.y)*.455);
 float r=length(p);
 if(r>1.055){gl_FragColor=vec4(0.0);return;}
 if(r>1.0){
  float glow=pow(max(0.0,1.0-(r-1.0)/.055),3.0);
  gl_FragColor=daylight>.5?vec4(.48,.65,.79,glow*.10):(titanium>.5?vec4(.30,.46,.61,glow*.16):vec4(.12,.44,.69,glow*.28));
  return;
 }
 vec3 n=vec3(p,sqrt(max(0.0,1.0-dot(p,p))));
 vec2 uv=vec2(fract(atan(n.x,n.z)/6.2831853+.5+angle/6.2831853),.5-asin(n.y)/3.1415927);
 vec3 tex=texture2D(earth,uv).rgb;
 float diffuse=max(0.0,dot(n,normalize(vec3(-.5,.4,1.0))));
 vec3 color;
 if(daylight>.5){
  // A cool daylight material: ocean blue, silver-white relief, subtle city accents.
  float terrain=smoothstep(.075,.24,dot(tex,vec3(.2126,.7152,.0722)));
  float city=smoothstep(.02,.25,tex.r-tex.b);
  vec3 surface=mix(vec3(.70,.82,.91),vec3(.94,.965,.98),terrain);
  surface=mix(surface,accent,city*.28);
  color=surface*(.88+.14*diffuse);
  color=mix(color,vec3(.80,.90,.97),pow(1.0-n.z,3.0)*.30);
 }else{
  if(titanium>.5){
   float city=smoothstep(.02,.25,tex.r-tex.b);
   float luminance=dot(tex,vec3(.2126,.7152,.0722));
   tex=mix(tex,vec3(.87,.95,1.0)*luminance*1.12,city);
  }
  float light=.48+.8*diffuse;
  vec3 rim=vec3(.12,.37,.6)*pow(1.0-n.z,3.0)*.48;
  color=tex*light+rim;
 }
 gl_FragColor=vec4(color,1.0-smoothstep(.997,1.0,r));
}`));
   gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(p));gl.useProgram(p);
   const buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,-1,1,1,-1,1,1]),gl.STATIC_DRAW);const a=gl.getAttribLocation(p,'a');gl.enableVertexAttribArray(a);gl.vertexAttribPointer(a,2,gl.FLOAT,false,0,0);
   const tex=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tex);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
   const size=gl.getUniformLocation(p,'size'),angle=gl.getUniformLocation(p,'angle'),daylight=gl.getUniformLocation(p,'daylight'),accent=gl.getUniformLocation(p,'accent'),titanium=gl.getUniformLocation(p,'titanium');
   textureImage.onload=()=>{gl.bindTexture(gl.TEXTURE_2D,tex);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,textureImage);ready=true;stage.dataset.render='webgl';};
   render=t=>{const w=Math.min(1000,Math.round(stage.clientWidth*Math.min(devicePixelRatio,1.25))),h=Math.round(w*stage.clientHeight/stage.clientWidth);if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;gl.viewport(0,0,w,h);}gl.useProgram(p);gl.uniform2f(size,w,h);gl.uniform1f(angle,t*.065-.24);gl.uniform1f(daylight,material.light?1:0);gl.uniform1f(titanium,material.titanium?1:0);gl.uniform3fv(accent,material.accent);gl.drawArrays(gl.TRIANGLES,0,6);};
   canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();ready=false;});
  }catch(error){stage.dataset.render='fallback';stage.dataset.renderReason=String(error.message);}
 }
 if(!gl||stage.dataset.render==='fallback'){
  const cpuCanvas=document.createElement('canvas');cpuCanvas.id='earth-canvas';cpuCanvas.setAttribute('role','img');cpuCanvas.setAttribute('aria-label',en?'Rotating globe showing global business roles':'持续转动的地球，展示全球经营目标');canvas.replaceWith(cpuCanvas);
  const ctx=cpuCanvas.getContext('2d'),res=innerWidth<761?360:480;
  cpuCanvas.width=cpuCanvas.height=res;stage.dataset.render='canvas-sphere';
  if(!gl)stage.dataset.renderReason='WebGL unavailable; spherical Canvas renderer enabled';
  let loaded=false;
  const load=()=>{
   if(loaded)return;loaded=true;
   const src=document.createElement('canvas');src.width=textureImage.naturalWidth;src.height=textureImage.naturalHeight;
   const sctx=src.getContext('2d',{willReadFrequently:true});sctx.drawImage(textureImage,0,0);
   const pixels=sctx.getImageData(0,0,src.width,src.height).data,frame=ctx.createImageData(res,res),pts=[],halo=[];
   for(let y=0;y<res;y++)for(let x=0;x<res;x++){
    const nx=(x+.5-res/2)/(res*.455),ny=(res/2-y-.5)/(res*.455),r2=nx*nx+ny*ny,at=(y*res+x)*4;
    if(r2>1.112)continue;
    if(r2>1){halo.push([at,Math.pow(Math.max(0,1-(Math.sqrt(r2)-1)/.055),3)]);continue;}
    const z=Math.sqrt(1-r2),u=(Math.atan2(nx,z)/(2*Math.PI)+.5)*src.width;
    const v=Math.min(src.height-1,Math.floor((.5-Math.asin(ny)/Math.PI)*src.height)),diffuse=Math.max(0,(-nx*.5+ny*.4+z)/1.1874),edge=Math.pow(1-z,3);
    pts.push([at,u,v*src.width,.48+.8*diffuse,edge*.48,.88+.14*diffuse,edge*.30]);
    frame.data[at+3]=Math.round(255*Math.min(1,(1-Math.sqrt(r2))/.003));
   }
   let paletteKey='',dayPixels=null,nightPixels=pixels;
   const oceanColor=[.70,.82,.91],landColor=[.94,.965,.98],rimColor=[204,229.5,247.35];
   const smooth=(lo,hi,value)=>{const t=Math.min(1,Math.max(0,(value-lo)/(hi-lo)));return t*t*(3-2*t);};
   render=t=>{
    if(paletteKey!==material.key){
     paletteKey=material.key;
     if(material.light){
      dayPixels=new Uint8ClampedArray(pixels.length);
      for(let i=0;i<pixels.length;i+=4){
       const terrain=smooth(.075,.24,(pixels[i]*.2126+pixels[i+1]*.7152+pixels[i+2]*.0722)/255);
       const city=smooth(.02,.25,(pixels[i]-pixels[i+2])/255)*.28;
       for(let c=0;c<3;c++){
        const ocean=oceanColor[c],land=landColor[c],surface=ocean+(land-ocean)*terrain;
        dayPixels[i+c]=(surface+(material.accent[c]-surface)*city)*255;
       }
      }
     }
     if(!material.light&&material.titanium){
      nightPixels=new Uint8ClampedArray(pixels.length);
      const reflection=[.87,.95,1.0];
      for(let i=0;i<pixels.length;i+=4){
       const city=smooth(.02,.25,(pixels[i]-pixels[i+2])/255);
       const luminance=(pixels[i]*.2126+pixels[i+1]*.7152+pixels[i+2]*.0722)*1.12;
       for(let c=0;c<3;c++)nightPixels[i+c]=pixels[i+c]+(luminance*reflection[c]-pixels[i+c])*city;
      }
     }else nightPixels=pixels;
     halo.forEach(([at,glow])=>{
      const rgb=material.light?[122,166,201]:material.titanium?[76.5,117.3,155.55]:[31,112,176];
      frame.data[at]=rgb[0];frame.data[at+1]=rgb[1];frame.data[at+2]=rgb[2];frame.data[at+3]=Math.round(glow*(material.light?25.5:material.titanium?40.8:71));
     });
    }
    const shift=(t*.065-.24)/(2*Math.PI)*src.width;
    for(let j=0;j<pts.length;j++){
     const p=pts[j],sx=((Math.floor(p[1]+shift)%src.width)+src.width)%src.width,from=(p[2]+sx)*4;
     if(material.light){
      for(let c=0;c<3;c++){const base=dayPixels[from+c]*p[5];frame.data[p[0]+c]=base+(rimColor[c]-base)*p[6];}
     }else{
      frame.data[p[0]]=nightPixels[from]*p[3]+31*p[4];frame.data[p[0]+1]=nightPixels[from+1]*p[3]+94*p[4];frame.data[p[0]+2]=nightPixels[from+2]*p[3]+153*p[4];
     }
    }
    ctx.putImageData(frame,0,0);
   };
   ready=true;
  };
  textureImage.addEventListener('load',load,{once:true});if(textureImage.complete&&textureImage.naturalWidth)load();
 }
 const draw=now=>{
 v1.globeFrame=0;
 if(document.hidden||!globeInView){last=0;return;}
 const focused=$('#orbit-goals').contains(document.activeElement);
 const moving=!v1.globePaused&&(!v1.reduced||v1.globeOptIn)&&!focused;
 const delta=last?Math.min((now-last)/1000,.08):0;last=now;
 if(moving)v1.globeTime+=delta;
 if(moving&&now-lastDraw<50){v1.globeFrame=requestAnimationFrame(draw);return;}
 lastDraw=now;
 const t=v1.globeTime;if(ready&&(t!==lastTextureTime||stage.clientWidth!==lastWidth)){render(t);lastTextureTime=t;lastWidth=stage.clientWidth;}if(stage.dataset.rotation!==t.toFixed(2))stage.dataset.rotation=t.toFixed(2);
  goalLabels.forEach((b,j)=>{const age=(t+j*6)%18,round=Math.floor((t+j*6)/18),idx=(round*3+j*7)%globeRoles.length,lon=.78-age*.087,lat=[.49,-.05,-.52][j],w=stage.clientWidth,h=stage.clientHeight,r=Math.min(w,h)*.455,rawX=w*.5+Math.sin(lon)*Math.cos(lat)*r,half=b.offsetWidth/2,edge=innerWidth<761?24:40,left=stage.getBoundingClientRect().left,x=Math.max(edge-left+half,Math.min(innerWidth-edge-left-half,rawX)),y=h*.5-Math.sin(lat)*r;const opacity=v1.reduced?1:Math.min(1,age/1.2,(18-age)/1.2);b.style.transform=`translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-50%)`;b.style.opacity=String(opacity);b.dataset.lit=String(age>2&&age<10);b.style.setProperty('--signal-intensity',String(.48+.52*Math.max(0,1-Math.abs(age-6)/6)));b.style.visibility=opacity<.05?'hidden':'visible';if(b.dataset.orbitGoal!==String(idx)){b.dataset.orbitGoal=String(idx);b.querySelector('.orbit-kind').textContent=globeRoles[idx].name;b.querySelector('b').textContent=globeRoles[idx].role;b.setAttribute('aria-label',globeRoles[idx].role);}});
 
if(moving)v1.globeFrame=requestAnimationFrame(draw);
};
 const wake=()=>{if(!document.hidden&&globeInView&&!v1.globeFrame){last=0;v1.globeFrame=requestAnimationFrame(draw);}};
 const suspend=()=>{cancelAnimationFrame(v1.globeFrame);v1.globeFrame=0;last=0;};
 v1.globeRefresh=()=>{material=readGlobeMaterial();lastTextureTime=-1;wake();};
 if('IntersectionObserver'in window)new IntersectionObserver(entries=>{globeInView=entries[0].isIntersecting;if(globeInView)wake();else suspend();},{rootMargin:'100px'}).observe(stage);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)suspend();else wake();});
 stage.addEventListener('focusin',()=>{suspend();wake();});
 stage.addEventListener('focusout',()=>queueMicrotask(wake));
 textureImage.addEventListener('load',()=>v1.globeRefresh());
 window.addEventListener('resize',()=>v1.globeRefresh());
 window.addEventListener('pageshow',wake);
 window.addEventListener('pagehide',suspend);
 if(v1.reduced)v1.globePaused=true;
 wake();
}


// App demo: plays only while visible, never under reduced motion, and the visitor can always pause it.
(function workDemo(){
 const video=document.querySelector('#work-video'),toggle=document.querySelector('#work-video-toggle'),steps=[...document.querySelectorAll('#work-steps li')];if(!video||!toggle)return;
 const motion=matchMedia('(prefers-reduced-motion: reduce)');
 const en=document.documentElement.lang==='en',starts=steps.map(step=>Number(step.dataset.start));
 let userPaused=false,inView=false;
 function label(){const playing=!video.paused;toggle.setAttribute('aria-pressed',String(playing));toggle.querySelector('.work-video-label').textContent=playing?(en?'Pause demo':'暂停演示'):(en?'Play demo':'播放演示');toggle.classList.toggle('is-playing',playing);}
 function play(){video.preload='auto';const attempt=video.play();if(attempt)attempt.catch(()=>{});}
 const live=document.querySelector('#work-live');
 function chapter(){const t=video.currentTime,end=video.duration||starts[starts.length-1]+8;let index=0;starts.forEach((start,i)=>{if(t>=start)index=i;});steps.forEach((step,i)=>{const from=starts[i],to=starts[i+1]??end;step.classList.toggle('is-active',i===index);step.style.setProperty('--p',i<index?1:i>index?0:Math.min(1,(t-from)/(to-from)).toFixed(3));});if(live)live.textContent=steps[index].querySelector('p').textContent;}
 video.addEventListener('play',label);video.addEventListener('pause',label);video.addEventListener('timeupdate',chapter);
 toggle.addEventListener('click',()=>{if(video.paused){userPaused=false;play();}else{userPaused=true;video.pause();}});
 steps.forEach((step,i)=>step.querySelector('.work-step-seek').addEventListener('click',()=>{video.currentTime=starts[i];chapter();userPaused=false;play();}));
 new IntersectionObserver(entries=>entries.forEach(entry=>{inView=entry.isIntersecting;if(inView&&!userPaused&&!motion.matches)play();else if(!inView)video.pause();}),{threshold:.25}).observe(video);
 motion.addEventListener?.('change',()=>{if(motion.matches)video.pause();else if(inView&&!userPaused)play();});
 chapter();label();
})();

initEarth();document.querySelector('.menu-toggle').addEventListener('click',e=>{const m=$('#mobile-nav');m.hidden=!m.hidden;e.currentTarget.setAttribute('aria-expanded',String(!m.hidden));});$('#mobile-nav').addEventListener('click',()=>{$('#mobile-nav').hidden=true;document.querySelector('.menu-toggle').setAttribute('aria-expanded','false');});document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('#mobile-nav').hidden){$('#mobile-nav').hidden=true;const toggle=document.querySelector('.menu-toggle');toggle.setAttribute('aria-expanded','false');toggle.focus();}});document.addEventListener('click',e=>{if(!e.target.closest('.nav,#mobile-nav')){$('#mobile-nav').hidden=true;document.querySelector('.menu-toggle').setAttribute('aria-expanded','false');}});})();
