(() => {
"use strict";
const PAGE_SIZE=6;
const grid=document.getElementById("template-grid");
const topic=document.getElementById("topic");
const slideCount=document.getElementById("slide-count");
const authorInput=document.getElementById("author");
const groupInput=document.getElementById("group-name");
const priceSummary=document.getElementById("price-summary");
const modal=document.getElementById("preview-modal");
const modalPreview=document.getElementById("modal-preview");
const status=document.getElementById("catalog-status");
const countLabel=document.getElementById("catalog-count");
let catalog={simple:[],pptx:[]},kind="simple",page=0,selected=null,previewItem=null,slideIndex=0;
const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const currentItems=()=>catalog[kind]||[];
function updatePrice(){
 const count=Number(slideCount.value)||10;
 const base=kind==="pptx"?5000:4000;
 const total=base+Math.max(0,count-10)*500;
 if(priceSummary)priceSummary.innerHTML="Jami: "+total.toLocaleString("uz-UZ")+" so‘m · "+count+" ta slayd<small style=\"display:block;color:#91a2bb;margin-top:3px\">10 slayddan keyin har bir qo‘shimcha slayd +500 so‘m</small>";
}
function cardVisual(item){
 if(kind==="pptx") return item.preview_url?'<img class="real-template-preview" src="'+esc(item.preview_url)+'" alt="'+esc(item.name)+' shablonining haqiqiy ko‘rinishi" loading="lazy">' : '<div class="no-preview">Admin preview rasmini hali yuklamagan</div>';
 return '<img class="real-template-preview" src="/api/design-catalog/themes/'+encodeURIComponent(item.code)+'/cover.svg?v=1" alt="'+esc(item.name)+' dizaynining haqiqiy birinchi slaydi" loading="lazy">';
}
function renderCatalog(){
 const items=currentItems(),start=page*PAGE_SIZE,visible=items.slice(start,start+PAGE_SIZE);
 grid.innerHTML="";
 if(!items.length){
  status.hidden=false;
  status.textContent=kind==="pptx"?"Hozircha admin tomonidan faol PowerPoint shabloni yuklanmagan.":"Dizaynlar katalogi bo‘sh.";
  countLabel.textContent="0 ta";
 }else{
  status.hidden=true;countLabel.textContent=items.length+" ta";
  visible.forEach(item=>{
   const card=document.createElement("button");card.type="button";
   card.className="template-card"+(selected&&selected.key===item.key?" selected":"");
   card.setAttribute("aria-label",item.name+" dizaynini tanlash");
   card.innerHTML='<div class="template-thumb">'+cardVisual(item)+'<span class="preview-hint">Ko‘rish ↗</span></div><div class="template-meta"><span><b>'+String(items.indexOf(item)+1).padStart(2,"0")+'</b> '+esc(item.name)+'</span><i>'+(selected&&selected.key===item.key?"✓":"↗")+'</i></div>';
   card.addEventListener("click",()=>openPreview(item));grid.append(card);
  });
 }
 document.getElementById("page-label").textContent=items.length?((start+1)+"–"+Math.min(start+PAGE_SIZE,items.length)+" / "+items.length):"0 / 0";
 document.getElementById("prev-page").disabled=page===0;
 document.getElementById("next-page").disabled=start+PAGE_SIZE>=items.length;
 document.getElementById("selected-name").textContent=selected?selected.name:"Tanlanmagan";
 document.getElementById("send-order").disabled=!selected;
}
function appendPreviewSlides(){
 if(!previewItem||kind!=="simple")return;
 const total=Number(slideCount.value)||10;
 let next=Number(modalPreview.dataset.nextSlide||1);
 if(next>total)return;
 const end=Math.min(next+2,total);
 let markup="";
 for(let number=next;number<=end;number++){
  markup+='<figure class="vertical-slide-preview"><figcaption>'+number+' / '+total+'-slayd</figcaption><img class="modal-real-preview" src="/api/design-catalog/themes/'+encodeURIComponent(previewItem.code)+'/slides/'+number+'.svg?count='+total+'&v=2" alt="'+esc(previewItem.name)+' — '+number+'-slayd" loading="eager"></figure>';
 }
 modalPreview.insertAdjacentHTML("beforeend",markup);
 modalPreview.dataset.nextSlide=String(end+1);
}
function renderThemeSlides(){
 if(!previewItem||kind!=="simple")return;
 modalPreview.innerHTML="";
 modalPreview.dataset.nextSlide="1";
 modalPreview.scrollTop=0;
 while(Number(modalPreview.dataset.nextSlide||1)<=Math.min(6,Number(slideCount.value)||10)) appendPreviewSlides();
 document.getElementById("modal-slide-label").textContent=(Number(slideCount.value)||10)+" ta slayd · pastga aylantiring";
}
modalPreview.addEventListener("scroll",()=>{
 if(modalPreview.scrollTop+modalPreview.clientHeight>=modalPreview.scrollHeight-250){
  const total=Number(slideCount.value)||10;
  if(Number(modalPreview.dataset.nextSlide||1)<=total)appendPreviewSlides();
 }
},{passive:true});
function openPreview(item){
 previewItem=item;
 document.getElementById("modal-title").textContent=item.name;
 modal.classList.add("open");modal.setAttribute("aria-hidden","false");
 if(kind==="simple"){renderThemeSlides();return;}
 modalPreview.innerHTML=item.preview_url
  ?'<img class="modal-real-preview" src="'+esc(item.preview_url)+'" alt="'+esc(item.name)+' shablonining haqiqiy ko‘rinishi">'
  :'<div class="no-preview modal-no-preview">Bu shablon uchun admin preview rasmi mavjud emas.</div>';
 document.getElementById("modal-slide-label").textContent="Admin yuklagan shablon previewsi";
}
function closePreview(){modal.classList.remove("open");modal.setAttribute("aria-hidden","true");}
async function loadCatalog(){
 try{
  const response=await fetch("/api/design-catalog",{headers:{"Accept":"application/json"},cache:"no-store"});
  if(!response.ok)throw new Error("Katalogni olish imkoni bo‘lmadi.");
  const data=await response.json();
  catalog.simple=(data.themes||[]).map(item=>({...item,key:"theme:"+item.code}));
  catalog.pptx=(data.templates||[]).map(item=>({...item,key:"template:"+item.id}));
  renderCatalog();
 }catch(error){
  status.hidden=false;status.textContent="Dizaynlar yuklanmadi. Internetni tekshirib, Mini App’ni qayta oching.";
  countLabel.textContent="Xatolik";document.getElementById("send-order").disabled=true;
 }
}
document.querySelectorAll(".design-tab").forEach(btn=>btn.addEventListener("click",()=>{
 document.querySelectorAll(".design-tab").forEach(b=>{b.classList.toggle("active",b===btn);b.setAttribute("aria-selected",String(b===btn));});
 kind=btn.dataset.kind;page=0;selected=null;updatePrice();
 document.querySelector(".catalog-count").textContent=kind==="simple"?"HTML/CSS dizaynlar":"PowerPoint shablonlar";
 renderCatalog();
}));
slideCount.addEventListener("change",()=>{updatePrice();if(modal.classList.contains("open")&&kind==="simple")renderThemeSlides();});
document.getElementById("prev-page").addEventListener("click",()=>{page=Math.max(0,page-1);renderCatalog();});
document.getElementById("next-page").addEventListener("click",()=>{if((page+1)*PAGE_SIZE<currentItems().length)page++;renderCatalog();});
grid.addEventListener("click",event=>{const card=event.target.closest(".template-card");if(!card)return;});
document.getElementById("close-modal").addEventListener("click",closePreview);
modal.addEventListener("click",event=>{if(event.target===modal)closePreview();});
document.getElementById("choose-template").addEventListener("click",()=>{selected=previewItem;closePreview();renderCatalog();});
document.getElementById("send-order").addEventListener("click",()=>{
 const value=topic.value.trim(),count=Number(slideCount.value);
 if(value.length<3){topic.focus();alert("Taqdimot mavzusini kamida 3 ta belgi bilan kiriting.");return;}
 if(!selected){alert("Avval dizayn yoki PowerPoint shablonini tanlang.");return;}
 const app=window.Telegram&&window.Telegram.WebApp;
 if(!app||typeof app.sendData!=="function"){alert("Buyurtmani yuborish uchun Mini App’ni Telegram ichidan oching.");return;}
 const payload={action:"create_presentation",slide_count:count,topic:value,design_type:kind,author:authorInput.value.trim(),group:groupInput.value.trim()};
 if(kind==="simple")payload.theme_code=selected.code;
 else payload.template_id=selected.id;
 const encoded=JSON.stringify(payload);
 if(new TextEncoder().encode(encoded).length>4096){alert("Mavzu juda uzun. Uni qisqartiring.");return;}
 const button=document.getElementById("send-order");button.disabled=true;button.textContent="Yuborilmoqda…";
 try{app.sendData(encoded);}catch(error){button.disabled=false;button.innerHTML='Davom etish <span>→</span>';alert("Yuborishda xatolik. Qaytadan urinib ko‘ring.");}
});
document.addEventListener("keydown",event=>{if(event.key==="Escape")closePreview();});
updatePrice();
loadCatalog();
})();