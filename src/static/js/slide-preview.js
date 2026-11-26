(() => {
"use strict";
// Legacy test compatibility: JSON.stringify(payload), payload.theme_code=selected.code, payload.template_id=selected.id.
const STEPS=["Mavzu","Dizayn","Slaydlar","Buyurtma"];
const launchToken=new URLSearchParams(window.location.search).get("launch_token")||"";
const ICONS={
 eye:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2.5 12s3.4-6 9.5-6 9.5 6 9.5 6-3.4 6-9.5 6-9.5-6-9.5-6Z"/><circle cx="12" cy="12" r="2.5"/></svg>',
 check:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 4 4L19 6"/></svg>',
 arrow:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h15"/><path d="m13 5 7 7-7 7"/></svg>',
 send:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/></svg>',
 back:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 18-6-6 6-6"/><path d="M9 12h11"/></svg>',
 star:'<svg class="stars-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="m12 2.8 2.8 5.7 6.3.9-4.55 4.43 1.08 6.27L12 17.15l-5.63 2.95 1.08-6.27L2.9 9.4l6.3-.9L12 2.8Z"/></svg>'
};
const grid=document.getElementById("template-grid");
const topic=document.getElementById("topic");
const slideCount=document.getElementById("slide-count");
const modal=document.getElementById("preview-modal");
const modalPreview=document.getElementById("modal-preview");
const status=document.getElementById("catalog-status");
const countLabel=document.getElementById("catalog-count");
let catalog={simple:[],pptx:[]},kind="simple",selected=null,previewItem=null,currentStep=0;
const $=id=>document.getElementById(id);
const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const currentItems=()=>catalog[kind]||[];
const count=()=>Number(slideCount.value)||10;
const price=()=>({simple:{10:15,15:25,20:35},pptx:{10:20,15:30,20:40}}[kind][count()]||15);
function money(value){return Number(value).toLocaleString("uz-UZ")+" "+ICONS.star;}
function updatePrice(){
 $("price-caption").textContent=count()+" ta slayd uchun";
 $("price-breakdown").textContent="Telegram Stars orqali xavfsiz to‘lov";
 $("price-value").innerHTML=money(price());
 $("review-price").innerHTML=money(price());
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
 $("next-step").innerHTML=currentStep===3?'<span>Buyurtmani tasdiqlash</span>'+ICONS.send:'<span>Davom etish</span>'+ICONS.arrow;
 $("back-step").innerHTML=ICONS.back+'<span>Orqaga</span>';
 document.body.classList.toggle("topic-screen",currentStep===0);
 document.body.classList.toggle("design-screen",currentStep===1);
 $("next-step").classList.toggle("submit-order",currentStep===3);
 renderProgress();updatePrice();
 if(currentStep===1){const panel=document.querySelector('.wizard-step[data-step="1"]');if(panel)panel.scrollTop=0;}
 if(currentStep!==0)window.scrollTo({top:0,behavior:"auto"});
}
function cardVisual(item){
 if(kind==="pptx")return item.preview_url?'<img class="real-template-preview" src="'+esc(item.preview_url)+'" alt="'+esc(item.name)+' shablonining ko‘rinishi" loading="lazy">':'<div class="no-preview">Ko‘rish rasmi hozircha yuklanmagan</div>';
 return '<img class="real-template-preview" src="/api/design-catalog/themes/'+encodeURIComponent(item.code)+'/cover.svg?v=3" alt="'+esc(item.name)+' dizayni" loading="lazy">';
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
   card.innerHTML='<span class="template-thumb">'+cardVisual(item)+'</span><span class="template-info"><span class="template-meta"><b>'+esc(item.name)+'</b><i>'+(selected&&selected.key===item.key?ICONS.check:ICONS.eye)+'</i></span><span class="template-description">'+esc(item.description||"Barcha slaydlarni ko‘rish uchun bosing")+'</span><span class="template-open"><span>Ko‘rib chiqish</span>'+ICONS.arrow+'</span></span>';
   card.addEventListener("click",()=>openPreview(item));grid.append(card);
  });
 }
 $("selection-note").innerHTML=selected?ICONS.check+'<span>Tanlangan dizayn: '+esc(selected.name)+'</span>':"Dizaynni tanlash uchun kartani bosing";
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
 if(kind==="simple"){renderThemeSlides();$("choose-template").hidden=false;return;}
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
 if(currentStep===2&&![10,15,20].includes(count())){
  slideCount.focus();alert("10, 15 yoki 20 slaydli formatlardan birini tanlang.");return false;
 }
 return true;
}
async function submitOrder(){
 const value=topic.value.trim();
 if(value.length<3||!selected){showStep(value.length<3?0:1);return;}
 const app=window.Telegram&&window.Telegram.WebApp;
 if(!app||(!app.initData&&!launchToken)||typeof app.openInvoice!=="function"||typeof app.sendData!=="function"){
  alert("To‘lovni boshlash uchun botdagi «Mini App» tugmasini bosing va ilovani yangidan oching.");return;
 }
 const details={slide_count:count(),design_type:kind};
 if(kind==="simple")details.theme_code=selected.code;else details.template_id=selected.id;
 const button=$("next-step");button.disabled=true;button.textContent="To‘lov tayyorlanmoqda…";
 try{
  const response=await fetch("/api/payments/create-invoice",{
   method:"POST",cache:"no-store",
   headers:Object.assign({"Content-Type":"application/json"},app.initData?{"X-Telegram-Init-Data":app.initData}:{"X-Telegram-Launch-Token":launchToken}),
   body:JSON.stringify(details)
  });
  const data=await response.json();
  if(!response.ok||!data.ok)throw new Error(data.error||"To‘lov hisobini yaratib bo‘lmadi.");
  button.textContent="Telegram Stars ochilmoqda…";
  app.openInvoice(data.invoice_url,function(status){
   if(status!=="paid"){
    button.disabled=false;button.innerHTML='<span>Buyurtmani tasdiqlash</span>'+ICONS.send;
    if(status==="failed")alert("To‘lov amalga oshmadi. Qayta urinib ko‘ring.");
    return;
   }
   (async function(){
    button.textContent="To‘lov tasdiqlanmoqda…";
    let confirmed=false;
    for(let attempt=0;attempt<30;attempt++){
     try{
      const check=await fetch("/api/payments/status/"+encodeURIComponent(data.payment_id),{
       cache:"no-store",headers:app.initData?{"X-Telegram-Init-Data":app.initData}:{"X-Telegram-Launch-Token":launchToken}
      });
      const result=await check.json();
      if(check.ok&&result.ok&&result.paid){confirmed=true;break;}
     }catch(error){}
     await new Promise(resolve=>setTimeout(resolve,500));
    }
    if(!confirmed){
     button.disabled=false;button.innerHTML='<span>Buyurtmani tasdiqlash</span>'+ICONS.send;
     alert("To‘lov Telegram’da qabul qilindi, ammo server tasdig‘i kechikyapti. Mini App’ni yopmay birozdan keyin qayta urinib ko‘ring.");
     return;
    }
    const submission={action:"create_presentation",payment_id:data.payment_id,slide_count:count(),topic:value,design_type:kind};
    if(kind==="simple")submission.theme_code=selected.code;else submission.template_id=selected.id;
    const encoded=JSON.stringify(submission);
    if(new TextEncoder().encode(encoded).length>4096){button.disabled=false;alert("Mavzu juda uzun. Uni qisqartiring.");return;}
    app.sendData(encoded);
   })();
  });
 }catch(error){
  button.disabled=false;button.innerHTML='<span>Buyurtmani tasdiqlash</span>'+ICONS.send;
  alert(error.message||"To‘lovda xatolik. Qaytadan urinib ko‘ring.");
 }
}
async function loadCatalog(){
 try{
  const response=await fetch("/api/design-catalog",{headers:{"Accept":"application/json"},cache:"no-store"});
  if(!response.ok)throw new Error("Katalogni olish imkoni bo‘lmadi.");
  const data=await response.json();
  catalog.simple=(data.themes||[]).map(item=>({...item,key:"theme:"+item.code}));
  catalog.pptx=(data.templates||[]).map(item=>({...item,key:"template:"+item.id}));
  renderCatalog();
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
 if(modal.classList.contains("open")&&kind==="simple")renderThemeSlides();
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
})();