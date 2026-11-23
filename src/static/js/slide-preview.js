(() => {
const themes = ["minimal","professional","modern","corporate","gradient","dark","academic","creative","editorial","swiss","glass","nature","luxury","tech","warm"];
const names = ["Minimal","Professional","Modern","Corporate","Gradient","Dark","Academic","Creative","Editorial","Swiss Grid","Glass","Nature","Luxury","Tech","Warm"];
const select=document.getElementById("theme"), preview=document.getElementById("preview");
const countSelect=document.getElementById("slide-count");
themes.forEach((theme,i)=>{const o=document.createElement("option");o.value=theme;o.textContent=String(i+1).padStart(2,"0")+" · "+names[i];select.append(o)});
function buildSample(count){
 const slides=[
  {role:"title",title:"Sun’iy intellekt va ta’lim",subtitle:"Raqamli davrda yangi imkoniyatlar",eyebrow:"TEZ SLAYD · NAMUNA"},
  {role:"agenda",title:"Taqdimot rejasi",bullets:["Sun’iy intellekt tushunchasi","Ta’limdagi qo‘llanilishi","Imkoniyatlar va xavflar"]},
  {role:"introduction",title:"Mavzuning dolzarbligi",body:"Sun’iy intellekt ta’lim jarayonini shaxsiylashtirish, tahlil qilish va samaradorlikni oshirish imkonini beradi."}
 ];
 const bodyCount=count-6;
 for(let i=0;i<bodyCount;i++){
  slides.push({role:"content",title:"Asosiy yo‘nalishlar · "+(i+1),bullets:["Moslashtirilgan o‘qitish","Avtomatik baholash","Raqamli yordamchilar"]});
 }
 slides.push(
  {role:"conclusion",title:"Xulosa",body:"Texnologiya o‘qituvchini almashtirmaydi, balki uning imkoniyatlarini kengaytiradi."},
  {role:"references",title:"Foydalanilgan manbalar",bullets:["UNESCO — AI in Education","OECD — Digital Education Outlook","World Bank — Education Technology"]},
  {role:"thanks",title:"E’tiboringiz uchun rahmat",subtitle:"Savollaringiz bormi?"}
 );
 return slides;
}
function render(){
 const theme=select.value, sample=buildSample(Number(countSelect.value));
 preview.innerHTML="";
 sample.forEach((s,i)=>{
  const el=document.createElement("article");el.className="slide theme-"+theme+" role-"+s.role;
  const top=document.createElement("div");top.className="slide-top";
  top.innerHTML="<span>"+(s.eyebrow||"TEZ SLAYD · "+String(i+1).padStart(2,"0"))+"</span><span>"+String(i+1).padStart(2,"0")+"</span>";
  const main=document.createElement("div");main.className="slide-main";
  const copy=document.createElement("div");copy.className="slide-copy";
  const h=document.createElement("h1");h.textContent=s.title;copy.append(h);
  if(s.subtitle){const sub=document.createElement("p");sub.className="slide-subtitle";sub.textContent=s.subtitle;copy.append(sub)}
  if(s.body){const p=document.createElement("p");p.className="slide-body";p.textContent=s.body;copy.append(p)}
  if(s.bullets){const ul=document.createElement("ul");s.bullets.forEach(t=>{const li=document.createElement("li");li.textContent=t;ul.append(li)});copy.append(ul)}
  main.append(copy);
  const foot=document.createElement("div");foot.className="slide-footer";
  foot.innerHTML="<span>TEZ SLAYD</span><span>"+String(i+1).padStart(2,"0")+" / "+sample.length+"</span>";
  el.append(top,main,foot);preview.append(el);
 });
}
select.value="academic";select.addEventListener("change",render);
countSelect.addEventListener("change",render);render();
const sendButton=document.getElementById("send-order");
sendButton.addEventListener("click",()=>{
 const topic=document.getElementById("topic").value.trim();
 const slideCount=Number(countSelect.value);
 if(topic.length<3){alert("Mavzuni kamida 3 ta belgi bilan kiriting.");return}
 if(topic.length>1000){alert("Mavzu 1000 belgidan oshmasin.");return}
 const webApp=window.Telegram&&window.Telegram.WebApp;
 if(!webApp||typeof webApp.sendData!=="function"){alert("Buyurtma yuborish uchun Mini App’ni Telegram ichidan oching.");return}
 if(!themes.includes(select.value)){alert("Dizayn tanlovi noto‘g‘ri.");return}
 const payload=JSON.stringify({action:"create_presentation",slide_count:slideCount,theme_code:select.value,topic});
 if(new TextEncoder().encode(payload).length>4096){alert("Mavzu juda uzun. Uni qisqartiring.");return}
 sendButton.disabled=true;sendButton.textContent="Yuborilmoqda…";
 try{webApp.sendData(payload)}
 catch(error){sendButton.disabled=false;sendButton.textContent="🚀 Botga buyurtma yuborish";alert("Yuborishda xatolik. Qaytadan urinib ko‘ring.")}
});
})();