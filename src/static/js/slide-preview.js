(() => {
"use strict";
const PAGE_SIZE=6;
const STEPS=["Mavzu","Dizayn","Slaydlar","Muallif","Tekshirish"];
const grid=document.getElementById("template-grid");
const topic=document.getElementById("topic");
const slideCount=document.getElementById("slide-count");
const authorInput=document.getElementById("author");
const groupInput=document.getElementById("group-name");
const modal=document.getElementById("preview-modal");
const modalPreview=document.getElementById("modal-preview");
const status=document.getElementById("catalog-status");
const countLabel=document.getElementById("catalog-count");
let catalog={simple:[],pptx:[]},kind="simple",page=0,selected=null,previewItem=null,currentStep=0;
const $=id=>document.getElementById(id);
const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const currentItems=()=>catalog[kind]||[];
const count=()=>Number(slideCount.value)||10;
const price=()=>((kind==="pptx"?5000:4000)+Math.max(0,count()-10)*500);
function money(value){return Number(value).toLocaleString("uz-UZ")+" so‘m";}
function updatePrice(){
 $("price-caption").textContent=count()+" ta slayd uchun";
 $("price-value").innerHTML=money(price()).replace(" so‘m","")+" <small>so‘m</small>";
 $("review-price").textContent=money(price());
 $("review-count").textContent=count()+" ta slayd";
 $("review-design").textContent=selected?selected.name:"Tanlanmagan";
 $("review-topic").textContent=topic.value.trim()||"—";
 $("review-author").textContent=[authorInput.value.trim(),groupInput.value.trim()].filter(Boolean).join(" · ")||"Ko‘rsatilmagan";
 document.querySelectorAll(".count-option").forEach(button=>button.classList.toggle("active",Number(button.dataset.count)===count()));
}
function renderProgress(){
 const pct=((currentStep+1)/STEPS.length)*100;
 $("progress-label").textContent=(currentStep+1)+"-bosqich · "+STEPS[currentStep];
 $("progress-count").textContent=String(currentStep+1).padStart(2,"0")+" / 05";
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
 $("next-step").innerHTML=currentStep===4?'Buyurtmani yuborish <span>✓</span>':'Davom etish <span>→</span>';
 $("next-step").classList.toggle("submit-order",currentStep===4);
 renderProgress();updatePrice();
 window.scrollTo({top:0,behavior:"smooth"});
}
function cardVisual(item){
 if(kind==="pptx")return item.preview_url?'<img class="real-template-preview" src="'+esc(item.preview_url)+'" alt="'+esc(item.name)+' shablonining ko‘rinishi" loading="lazy">':'<div class="no-preview">Admin preview rasmini hali yuklamagan</div>';
 return '<img class="real-template-preview" src="/api/design-catalog/themes/'+encodeURIComponent(item.code)+'/cover.svg?v=1" alt="'+esc(item.name)+' dizayni" loading="lazy">';
}
function renderCatalog(){
 const items=currentItems(),start=page*PAGE_SIZE,visible=items.slice(start,start+PAGE_SIZE);
 grid.innerHTML="";
 if(!items.length){
  status.hidden=false;status.textContent=kind==="pptx"?"Hozircha faol PowerPoint shabloni mavjud emas.":"Dizaynlar katalogi bo‘sh.";
  countLabel.textContent="0 ta";
 }else{
  status.hidden=true;countLabel.textContent=items.length+" ta dizayn";
  visible.forEach(item=>{
   const card=document.createElement("button");card.type="button";
   card.className="template-card"+(selected&&selected.key===item.key?" selected":"");
   card.setAttribute("aria-label",item.name+" dizaynini ko‘rish");
   card.innerHTML='<div class="template-thumb">'+cardVisual(item)+'<span class="preview-hint">Barcha slaydlarni ko‘rish ↗</span></div><div class="template-meta"><span>'+esc(item.name)+'</span><i>'+(selected&&selected.key===item.key?"✓":"↗")+'</i></div>';
   card.addEventListener("click",()=>openPreview(item));grid.append(card);
  });
 }
 $("page-label").textContent=items.length?((start+1)+"–"+Math.min(start+PAGE_SIZE,items.length)+" / "+items.length):"0 / 0";
 $("prev-page").disabled=page===0;$("next-page").disabled=start+PAGE_SIZE>=items.length;
 $("selection-note").textContent=selected?"✓ Tanlandi: "+selected.name:"Hozircha dizayn tanlanmagan";
 $("selection-note").classList.toggle("has-selection",!!selected);
}
function appendPreviewSlides(){
 if(!previewItem||kind!=="simple")return;
 const total=count();let next=Number(modalPreview.dataset.nextSlide||1);
 if(next>total)return;
 const end=Math.min(next+2,total);let markup="";
 for(let number=next;number<=end;number++){
  markup+='<figure class="vertical-slide-preview"><figcaption>'+number+' / '+total+'-slayd</figcaption><img class="modal-real-preview" src="/api/design-catalog/themes/'+encodeURIComponent(previewItem.code)+'/slides/'+number+'.svg?count='+total+'&v=3" alt="'+esc(previewItem.name)+' — '+number+'-slayd" loading="eager"></figure>';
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
 if(kind==="simple"){renderThemeSlides();$("choose-template").hidden=false;return;}
 modalPreview.innerHTML=item.preview_url?'<img class="modal-real-preview" src="'+esc(item.preview_url)+'" alt="'+esc(item.name)+' shablonining ko‘rinishi">':'<div class="no-preview modal-no-preview">Bu shablon uchun admin preview rasmi mavjud emas.</div>';
 $("modal-slide-label").textContent="Admin yuklagan shablon previewsi";$("choose-template").hidden=false;
}
function closePreview(){modal.classList.remove("open");modal.setAttribute("aria-hidden","true");}
function validateStep(){
 if(currentStep===0){
  if(topic.value.trim().length<3){topic.focus();alert("Mavzuni kamida 3 ta belgi bilan kiriting.");return false;}
 }
 if(currentStep===1&&!selected){alert("Davom etishdan oldin bitta dizaynni tanlang.");return false;}
 if(currentStep===2&&!(count()>=10&&count()<=20)){slideCount.focus();alert("Slaydlar soni 10 dan 20 tagacha bo‘lishi kerak.");return false;}
 return true;
}
function submitOrder(){
 const value=topic.value.trim(),slideTotal=count();
 if(value.length<3||!selected){showStep(value.length<3?0:1);return;}
 const app=window.Telegram&&window.Telegram.WebApp;
 if(!app||typeof app.sendData!=="function"){alert("Buyurtmani yuborish uchun Mini App’ni Telegram ichidan oching.");return;}
 const payload={action:"create_presentation",slide_count:slideTotal,topic:value,design_type:kind,author:authorInput.value.trim(),group:groupInput.value.trim()};
 if(kind==="simple")payload.theme_code=selected.code;else payload.template_id=selected.id;
 const encoded=JSON.stringify(payload);
 if(new TextEncoder().encode(encoded).length>4096){alert("Mavzu juda uzun. Uni qisqartiring.");return;}
 const button=$("next-step");button.disabled=true;button.textContent="Yuborilmoqda…";
 try{app.sendData(encoded);}catch(error){button.disabled=false;button.innerHTML='Buyurtmani yuborish <span>✓</span>';alert("Yuborishda xatolik. Qaytadan urinib ko‘ring.");}
}
async function loadCatalog(){
 try{
  const response=await fetch("/api/design-catalog",{headers:{"Accept":"application/json"},cache:"no-store"});
  if(!response.ok)throw new Error("Katalogni olish imkoni bo‘lmadi.");
  const data=await response.json();
  catalog.simple=(data.themes||[]).map(item=>({...item,key:"theme:"+item.code}));
  catalog.pptx=(data.templates||[]).map(item=>({...item,key:"template:"+item.id}));
  renderCatalog();
 }catch(error){status.hidden=false;status.textContent="Dizaynlar yuklanmadi. Internetni tekshirib, qayta oching.";countLabel.textContent="Xatolik";}
}
document.querySelectorAll(".design-tab").forEach(button=>button.addEventListener("click",()=>{
 document.querySelectorAll(".design-tab").forEach(tab=>{tab.classList.toggle("active",tab===button);tab.setAttribute("aria-selected",String(tab===button));});
 kind=button.dataset.kind;page=0;selected=null;updatePrice();renderCatalog();
}));
$("prev-page").addEventListener("click",()=>{page=Math.max(0,page-1);renderCatalog();});
$("next-page").addEventListener("click",()=>{if((page+1)*PAGE_SIZE<currentItems().length)page++;renderCatalog();});
$("close-modal").addEventListener("click",closePreview);
modal.addEventListener("click",event=>{if(event.target===modal)closePreview();});
$("choose-template").addEventListener("click",()=>{selected=previewItem;closePreview();renderCatalog();updatePrice();});
$("back-step").addEventListener("click",()=>showStep(currentStep-1));
$("next-step").addEventListener("click",()=>{if(currentStep===4){submitOrder();return;}if(validateStep()){if(currentStep===3)updatePrice();showStep(currentStep+1);}});
document.querySelectorAll("[data-goto]").forEach(button=>button.addEventListener("click",()=>showStep(Number(button.dataset.goto))));
$("slide-count-grid").addEventListener("click",event=>{
 const button=event.target.closest("[data-count]");if(!button)return;
 slideCount.value=button.dataset.count;updatePrice();
});
slideCount.addEventListener("change",()=>{updatePrice();if(modal.classList.contains("open")&&kind==="simple")renderThemeSlides();});
[topic,authorInput,groupInput].forEach(input=>input.addEventListener("input",updatePrice));
document.addEventListener("keydown",event=>{if(event.key==="Escape")closePreview();});
showStep(0);loadCatalog();
})();