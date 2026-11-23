(() => {
"use strict";
const themes=["minimal","professional","modern","corporate","gradient","dark","academic","creative","editorial","swiss","glass","nature","luxury","tech","warm"];
const names=["Minimal","Professional","Modern","Corporate","Gradient","Dark","Academic","Creative","Editorial","Swiss Grid","Glass","Nature","Luxury","Tech","Warm"];
const select=document.getElementById("slide-count"),topic=document.getElementById("topic");
const grid=document.getElementById("template-grid"),modal=document.getElementById("preview-modal");
const modalPreview=document.getElementById("modal-preview");
let kind="simple",page=0,selected="academic",previewTheme="academic",slideIndex=0;
const perPage=6;
const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function sampleSlides(){
 const n=Number(select.value);
 const slides=[
 {role:"title",title:"Sun’iy intellekt va ta’lim",subtitle:"Raqamli davrda yangi imkoniyatlar",eyebrow:"TEZ SLAYD · NAMUNA"},
 {role:"agenda",title:"Taqdimot rejasi",bullets:["Sun’iy intellekt tushunchasi","Ta’limdagi qo‘llanilishi","Imkoniyatlar va xavflar"]},
 {role:"introduction",title:"Mavzuning dolzarbligi",body:"Sun’iy intellekt ta’lim jarayonini shaxsiylashtirish, tahlil qilish va samaradorlikni oshirish imkonini beradi."}
 ];
 for(let i=0;i<Math.max(1,n-6);i++)slides.push({role:"content",title:"Asosiy yo‘nalishlar · "+(i+1),bullets:["Moslashtirilgan o‘qitish","Avtomatik baholash","Raqamli yordamchilar"]});
 slides.push({role:"conclusion",title:"Xulosa",body:"Texnologiya o‘qituvchini almashtirmaydi, balki uning imkoniyatlarini kengaytiradi."},
 {role:"references",title:"Foydalanilgan manbalar",bullets:["UNESCO — AI in Education","OECD — Digital Education Outlook","World Bank — Education Technology"]},
 {role:"thanks",title:"E’tiboringiz uchun rahmat",subtitle:"Savollaringiz bormi?"});
 return slides.slice(0,n);
}
function slideMarkup(theme,s,i,total,compact=false){
 const bullets=s.bullets?'<ul>'+s.bullets.map(x=>'<li>'+esc(x)+'</li>').join("")+'</ul>':"";
 return '<article class="slide theme-'+theme+' role-'+s.role+(compact?' mini-slide':'')+'"><div class="slide-top"><span>'+esc(s.eyebrow||"TEZ SLAYD · NAMUNA")+'</span><span>'+String(i+1).padStart(2,"0")+'</span></div><div class="slide-main"><div class="slide-copy"><h1>'+esc(s.title)+'</h1>'+(s.subtitle?'<p class="slide-subtitle">'+esc(s.subtitle)+'</p>':"")+(s.body?'<p class="slide-body">'+esc(s.body)+'</p>':"")+bullets+'</div></div><div class="slide-footer"><span>TEZ SLAYD</span><span>'+String(i+1).padStart(2,"0")+' / '+total+'</span></div></article>';
}
function renderCatalog(){
 grid.innerHTML="";
 const start=page*perPage,items=themes.slice(start,start+perPage);
 items.forEach((theme,offset)=>{
  const idx=start+offset,card=document.createElement("button");
  card.type="button";card.className="template-card"+(selected===theme?" selected":"");
  card.setAttribute("aria-label",names[idx]+" dizaynini ko‘rish");
  const thumb=slideMarkup(theme,{role:"title",title:"Taqdimot sarlavhasi",subtitle:"Mavzu bo‘yicha qisqacha izoh",eyebrow:"TEZ SLAYD"},0,Number(select.value),true);
  card.innerHTML='<div class="template-thumb">'+thumb+'<span class="preview-hint">Ko‘rish ↗</span></div><div class="template-meta"><span><b>'+String(idx+1).padStart(2,"0")+'</b> '+names[idx]+'</span><i>'+(selected===theme?"✓":"↗")+'</i></div>';
  card.addEventListener("click",()=>openPreview(theme));grid.append(card);
 });
 document.getElementById("page-label").textContent=(start+1)+"–"+Math.min(start+perPage,themes.length)+" / "+themes.length;
 document.getElementById("prev-page").disabled=page===0;
 document.getElementById("next-page").disabled=start+perPage>=themes.length;
 document.getElementById("selected-name").textContent=names[themes.indexOf(selected)];
}
function openPreview(theme){
 previewTheme=theme;slideIndex=0;
 document.getElementById("modal-title").textContent=names[themes.indexOf(theme)];
 modal.classList.add("open");modal.setAttribute("aria-hidden","false");renderModal();
}
function closePreview(){modal.classList.remove("open");modal.setAttribute("aria-hidden","true")}
function renderModal(){
 const slides=sampleSlides();slideIndex=Math.max(0,Math.min(slideIndex,slides.length-1));
 modalPreview.innerHTML=slideMarkup(previewTheme,slides[slideIndex],slideIndex,slides.length);
 document.getElementById("modal-slide-label").textContent=(slideIndex+1)+" / "+slides.length;
 document.getElementById("modal-prev").disabled=slideIndex===0;
 document.getElementById("modal-next").disabled=slideIndex===slides.length-1;
}
document.querySelectorAll(".design-tab").forEach(btn=>btn.addEventListener("click",()=>{
 document.querySelectorAll(".design-tab").forEach(b=>{b.classList.toggle("active",b===btn);b.setAttribute("aria-selected",String(b===btn))});
 kind=btn.dataset.kind;
 // Both catalogs use the currently available theme IDs; source-specific catalogs can be connected without changing the layout.
 document.querySelector(".catalog-count").textContent=kind==="simple"?"15 ta dizayn":"15 ta shablon";
 page=0;renderCatalog();
}));
document.getElementById("prev-page").addEventListener("click",()=>{page=Math.max(0,page-1);renderCatalog()});
document.getElementById("next-page").addEventListener("click",()=>{if((page+1)*perPage<themes.length)page++;renderCatalog()});
document.getElementById("close-modal").addEventListener("click",closePreview);
modal.addEventListener("click",e=>{if(e.target===modal)closePreview()});
document.getElementById("modal-prev").addEventListener("click",()=>{slideIndex--;renderModal()});
document.getElementById("modal-next").addEventListener("click",()=>{slideIndex++;renderModal()});
document.getElementById("choose-template").addEventListener("click",()=>{selected=previewTheme;closePreview();renderCatalog()});
select.addEventListener("change",()=>{renderCatalog();if(modal.classList.contains("open"))renderModal()});
document.addEventListener("keydown",e=>{if(e.key==="Escape")closePreview();if(modal.classList.contains("open")&&e.key==="ArrowRight"){slideIndex++;renderModal()}if(modal.classList.contains("open")&&e.key==="ArrowLeft"){slideIndex--;renderModal()}});
document.getElementById("send-order").addEventListener("click",()=>{
 const value=topic.value.trim(),slideCount=Number(select.value);
 if(value.length<3){topic.focus();alert("Taqdimot mavzusini kamida 3 ta belgi bilan kiriting.");return}
 const app=window.Telegram&&window.Telegram.WebApp;
 if(!app||typeof app.sendData!=="function"){alert("Buyurtma yuborish uchun Mini App’ni Telegram ichidan oching.");return}
 const payload=JSON.stringify({action:"create_presentation",slide_count:slideCount,theme_code:selected,topic:value,design_type:kind});
 if(new TextEncoder().encode(payload).length>4096){alert("Mavzu juda uzun. Uni qisqartiring.");return}
 const btn=document.getElementById("send-order");btn.disabled=true;btn.innerHTML="Yuborilmoqda…";
 try{app.sendData(payload)}catch(err){btn.disabled=false;btn.innerHTML='Davom etish <span>→</span>';alert("Yuborishda xatolik. Qaytadan urinib ko‘ring.")}
});
renderCatalog();
})();