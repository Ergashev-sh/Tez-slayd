(() => {
"use strict";
const STEPS=["Mavzu","Dizayn","Slaydlar","Buyurtma"];
const grid=document.getElementById("template-grid");
const topic=document.getElementById("topic");
const slideCount=document.getElementById("slide-count");
const modal=document.getElementById("preview-modal");
const modalPreview=document.getElementById("modal-preview");
const status=document.getElementById("catalog-status");
const countLabel=document.getElementById("catalog-count");
let catalog={simple:[],pptx:[]},kind="simple",selected=null,previewItem=null,currentStep=0;
let pricing={base_price_uzs:0,extra_slide_uzs:0,configured:false};
let pendingOrderKey="",pendingOrderSignature="";
const $=id=>document.getElementById(id);
const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const currentItems=()=>catalog[kind]||[];
const count=()=>Number(slideCount.value)||10;
const price=()=>Number(pricing.base_price_uzs||0)+Math.max(0,count()-10)*Number(pricing.extra_slide_uzs||0);
slideCount.innerHTML=Array.from({length:16},(_,i)=>10+i).map(n=>'<option value="'+n+'"'+(n===10?' selected':'')+'>'+n+' ta slayd</option>').join("");
function money(value){return Number(value).toLocaleString("uz-UZ")+" so‘m";}
function updatePrice(){
 $("price-caption").textContent=count()+" ta slayd uchun";
 if(!pricing.configured){
  $("price-breakdown").textContent="Narx admin tomonidan sozlanmagan";
  $("price-value").textContent="—";
  $("review-price").textContent="Narx sozlanmagan";
 }else{
  const base=Number(pricing.base_price_uzs||0),extra=Math.max(0,count()-10);
  $("price-breakdown").textContent=extra?money(base)+" + "+extra+" × "+money(pricing.extra_slide_uzs||0):"Server belgilagan boshlang‘ich narx";
  $("price-value").innerHTML=money(price()).replace(" so‘m","")+" <small>so‘m</small>";
  $("review-price").textContent=money(price());
 }
 $("review-count").textContent=count()+" ta slayd";
 $("review-design").textContent=selected?selected.name:"Tanlanmagan";
 $("review-topic").textContent=topic.value.trim()||"—";
 document.querySelectorAll(".count-option").forEach(button=>button.classList.toggle("active",Number(button.dataset.count)===count()));
}
function renderProgress(){
 const pct=((currentStep+1)/STEPS.length)*100;
 $("progress-label").textContent=(currentStep+1)+"-qadam · "+STEPS[currentStep];
 $("progress-count").textContent=String(currentStep+1).padStart(2,"0")+" / 04";
 $("progress-fill").style.width=pct+"%";
 document.querySelectorAll("#progress-steps span").forEach((item,index)=>{
  item.classList.toggle("active",index===currentStep);
  item.classList.toggle("done",index<currentStep);
 });
}
function showStep(index){
 currentStep=Math.max(0,Math.min(STEPS.length-1,index));
 document.querySelectorAll(".wizard-step").forEach((section,i)=>{
  const active=i===currentStep;
  section.hidden=!active;
  section.classList.toggle("active",active);
 });
 $("back-step").disabled=currentStep===0;
 $("next-step").innerHTML=currentStep===3?'Botga yuborish <span>✓</span>':'Davom etish <span>→</span>';
 $("next-step").classList.toggle("submit-order",currentStep===3);
 renderProgress();updatePrice();
 window.scrollTo({top:0,behavior:"smooth"});
}
function cardVisual(item){
 if(kind==="pptx")return item.preview_url?'<img class="real-template-preview" src="'+esc(item.preview_url)+'" alt="'+esc(item.name)+' shablonining ko‘rinishi" loading="lazy">':'<div class="no-preview">Ko‘rish rasmi hozircha yuklanmagan</div>';
 return '<div class="no-preview template-preview-placeholder"><b>TS</b><span>HTML / CSS dizayn</span></div>';
}
function renderCatalog(){
 const items=currentItems();
 grid.innerHTML="";
 if(!items.length){
  status.hidden=false;
  status.textContent=kind==="pptx"?"Hozircha maxsus PowerPoint shablonlari mavjud emas.":"Dizaynlar katalogi bo‘sh.";
  countLabel.textContent="0 ta";
 }else{
  status.hidden=true;
  countLabel.textContent=items.length+" ta dizayn";
  items.forEach(item=>{
   const card=document.createElement("button");card.type="button";
   card.className="template-card"+(selected&&selected.key===item.key?" selected":"");
   card.setAttribute("aria-label",item.name+" dizaynini to‘liq ko‘rish");
   card.innerHTML='<span class="template-thumb">'+cardVisual(item)+'</span><span class="template-info"><span class="template-meta"><b>'+esc(item.name)+'</b><i>'+(selected&&selected.key===item.key?"✓":"↗")+'</i></span><span class="template-description">'+esc(item.description||"Barcha slaydlarni ko‘rish uchun bosing")+'</span><span class="template-open">Barcha slaydlarni ko‘rish <span>→</span></span></span>';
   card.addEventListener("click",()=>openPreview(item));grid.append(card);
  });
 }
 $("selection-note").textContent=selected?"✓ Tanlangan dizayn: "+selected.name:"Dizaynni tanlash uchun kartani bosing";
 $("selection-note").classList.toggle("has-selection",!!selected);
}
function appendPreviewSlides(){
 if(!previewItem||kind!=="simple")return;
 const total=count();let next=Number(modalPreview.dataset.nextSlide||1);
 if(next>total)return;
 const end=Math.min(next+2,total);let markup="";
 for(let number=next;number<=end;number++){
  markup+='<figure class="vertical-slide-preview"><figcaption>'+number+' / '+total+'-slayd</figcaption><img class="modal-real-preview" src="/api/design-catalog/themes/'+encodeURIComponent(previewItem.code)+'/slides/'+number+'.svg?count='+total+'&v=5" alt="'+esc(previewItem.name)+' — '+number+'-slayd" loading="eager"></figure>';
 }
 modalPreview.insertAdjacentHTML("beforeend",markup);modalPreview.dataset.nextSlide=String(end+1);
}
function renderThemeSlides(){
 if(!previewItem||kind!=="simple")return;
 modalPreview.innerHTML="";modalPreview.dataset.nextSlide="1";modalPreview.scrollTop=0;
 while(Number(modalPreview.dataset.nextSlide||1)<=Math.min(6,count()))appendPreviewSlides();
 $("modal-slide-label").textContent=count()+" ta slayd · pastga aylantiring";
}
modalPreview.addEventListener("scroll",()=>{
 if(modalPreview.scrollTop+modalPreview.clientHeight>=modalPreview.scrollHeight-250&&Number(modalPreview.dataset.nextSlide||1)<=count())appendPreviewSlides();
},{passive:true});
function openPreview(item){
 previewItem=item;$("modal-title").textContent=item.name;
 modal.classList.add("open");modal.setAttribute("aria-hidden","false");
 document.body.classList.add("modal-open");
 if(kind==="simple"){
  modalPreview.innerHTML=item.preview_url
   ?'<iframe title="'+esc(item.name)+' dizayn previewsi" sandbox="allow-same-origin" style="width:100%;height:62vh;border:0;background:#fff;border-radius:12px" src="'+esc(item.preview_url)+'"></iframe>'
   :'<div class="no-preview modal-no-preview">Bu dizayn uchun preview mavjud emas.</div>';
  $("modal-slide-label").textContent="HTML/CSS dizayn previewsi";
  $("choose-template").hidden=false;return;
 }
 modalPreview.innerHTML=item.preview_url?'<img class="modal-real-preview" src="'+esc(item.preview_url)+'" alt="'+esc(item.name)+' shablonining ko‘rinishi">':'<div class="no-preview modal-no-preview">Bu shablon uchun admin preview rasmi mavjud emas.</div>';
 $("modal-slide-label").textContent="PowerPoint shabloni previewsi";$("choose-template").hidden=false;
}
function closePreview(){
 modal.classList.remove("open");modal.setAttribute("aria-hidden","true");
 document.body.classList.remove("modal-open");
}
function validateStep(){
 if(currentStep===0&&topic.value.trim().length<3){
  topic.focus();alert("Mavzuni kamida 3 ta belgi bilan kiriting.");return false;
 }
 if(currentStep===1&&!selected){
  alert("Davom etishdan oldin bitta dizaynni tanlang.");return false;
 }
 if(currentStep===2&&(count()<10||count()>25)){
  slideCount.focus();alert("10–25 oralig‘ida slayd sonini tanlang.");return false;
 }
 return true;
}
function makeIdempotencyKey(){
 if(window.crypto&&typeof window.crypto.randomUUID==="function")return window.crypto.randomUUID();
 const bytes=new Uint8Array(16);window.crypto.getRandomValues(bytes);
 return Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
}
async function submitOrder(){
 const value=topic.value.trim();
 if(value.length<3||!selected){showStep(value.length<3?0:1);return;}
 const app=window.Telegram&&window.Telegram.WebApp;
 if(!app||typeof app.initData!=="string"||!app.initData){
  alert("Buyurtmani yuborish uchun Mini App’ni Telegram ichidan oching.");return;
 }
 const templateId=selected.id||selected.code;
 if(!templateId){alert("Tanlangan dizayn identifikatori topilmadi.");return;}
 const signature=JSON.stringify({topic:value,slide_count:count(),template_id:templateId});
 if(signature!==pendingOrderSignature){pendingOrderSignature=signature;pendingOrderKey=makeIdempotencyKey();}
 const button=$("next-step");button.disabled=true;button.textContent="Yuborilmoqda…";
 try{
  const response=await fetch("/api/presentation/create",{
   method:"POST",cache:"no-store",
   headers:{"Content-Type":"application/json","X-Telegram-Init-Data":app.initData},
   body:JSON.stringify({topic:value,slide_count:count(),template_id:templateId,idempotency_key:pendingOrderKey})
  });
  const data=await response.json().catch(()=>({ok:false,error:"invalid_response"}));
  if(response.status===202&&data.ok===true){
   button.textContent="Buyurtma qabul qilindi";
   const message="Buyurtma #"+data.order_id+" qabul qilindi. "+money(data.amount_uzs)+". Tayyor fayl bot chatiga yuboriladi.";
   if(typeof app.showAlert==="function")app.showAlert(message);else alert(message);
   return;
  }
  button.disabled=false;button.innerHTML='Botga yuborish <span>✓</span>';
  let message=data.error||"Buyurtmani yaratishda xatolik.";
  if(response.status===402)message="Balans yetarli emas. Kerak: "+money(data.required_uzs)+", mavjud: "+money(data.balance_uzs)+". Avval balansni to‘ldiring.";
  else if(response.status===409&&data.error==="active_order_exists")message="Avvalgi buyurtmangiz hali tayyorlanmoqda.";
  if(typeof app.showAlert==="function")app.showAlert(message);else alert(message);
 }catch(error){
  button.disabled=false;button.innerHTML='Qayta urinish <span>↻</span>';
  const message="Aloqa uzildi. Qayta urinishda ayni so‘rov ID’si ishlatiladi.";
  if(typeof app.showAlert==="function")app.showAlert(message);else alert(message);
 }
}
async function loadCatalog(){
 try{
  const responses=await Promise.all([
   fetch("/api/design-catalog",{headers:{"Accept":"application/json"},cache:"no-store"}),
   fetch("/api/miniapp/config",{headers:{"Accept":"application/json"},cache:"no-store"})
  ]);
  if(!responses[0].ok)throw new Error("Katalogni olish imkoni bo‘lmadi.");
  const data=await responses[0].json();
  if(responses[1].ok){
   const config=await responses[1].json();
   pricing=config.pricing||pricing;
  }
  const templates=data.templates||[];
  catalog.simple=templates.filter(item=>item.type==="html").map(item=>({...item,code:item.id,key:"theme:"+item.id}));
  catalog.pptx=templates.filter(item=>item.type==="pptx").map(item=>({...item,key:"template:"+item.id}));
  renderCatalog();updatePrice();
 }catch(error){
  status.hidden=false;status.textContent="Dizaynlarni yuklab bo‘lmadi. Internetni tekshirib, qayta oching.";
  countLabel.textContent="Xatolik";
 }
}
document.querySelectorAll(".design-tab").forEach(button=>button.addEventListener("click",()=>{
 document.querySelectorAll(".design-tab").forEach(tab=>{
  tab.classList.toggle("active",tab===button);
  tab.setAttribute("aria-selected",String(tab===button));
 });
 kind=button.dataset.kind;selected=null;updatePrice();renderCatalog();
}));
$("close-modal").addEventListener("click",closePreview);
modal.addEventListener("click",event=>{if(event.target===modal)closePreview();});
$("choose-template").addEventListener("click",()=>{
 selected=previewItem;closePreview();renderCatalog();updatePrice();
});
$("back-step").addEventListener("click",()=>showStep(currentStep-1));
$("next-step").addEventListener("click",()=>{
 if(currentStep===3){submitOrder();return;}
 if(validateStep())showStep(currentStep+1);
});
document.querySelectorAll("[data-goto]").forEach(button=>button.addEventListener("click",()=>showStep(Number(button.dataset.goto))));
$("slide-count-grid").addEventListener("click",event=>{
 const button=event.target.closest("[data-count]");if(!button)return;
 slideCount.value=button.dataset.count;updatePrice();
});
slideCount.addEventListener("change",()=>{
 updatePrice();
 
});
topic.addEventListener("input",()=>{
 $("topic-counter").textContent=topic.value.length+" / 900";
 updatePrice();
});
document.querySelectorAll("[data-topic-example]").forEach(button=>button.addEventListener("click",()=>{
 topic.value=button.dataset.topicExample;
 $("topic-counter").textContent=topic.value.length+" / 900";
 topic.focus();updatePrice();
}));
$("topic-counter").textContent=topic.value.length+" / 900";
document.addEventListener("keydown",event=>{if(event.key==="Escape")closePreview();});
showStep(0);loadCatalog();

// Three-screen navigation shell (home → create → preparation handoff).
(function(){
 const home=document.getElementById("home-screen"),create=document.getElementById("create-screen");
 const nav=document.querySelector(".app-bottom-nav");
 if(!home||!create||!nav)return;
 function screen(name){const isHome=name==="home";home.hidden=!isHome;create.hidden=isHome;nav.querySelectorAll("button").forEach(b=>b.classList.toggle("active",b.dataset.homeNav===name));window.scrollTo({top:0,behavior:"smooth"});}
 document.getElementById("home-create")?.addEventListener("click",()=>screen("create"));
 nav.addEventListener("click",e=>{const b=e.target.closest("[data-home-nav]");if(!b)return;if(b.dataset.homeNav==="help"){alert("Yordam uchun botdagi /help buyrug‘idan foydalaning.");return;}screen(b.dataset.homeNav);});
 document.querySelector(".brand")?.addEventListener("click",e=>{e.preventDefault();screen("home");});
 screen("home");
})();

})();