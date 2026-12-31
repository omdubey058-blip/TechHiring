"use strict";
document.body.classList.add("enhanced");
const $=selector=>document.querySelector(selector);
const show=(selector,fn)=>{
 const node=$(selector);
 if(node){node.hidden=false;node.addEventListener("click",fn)}
};
let toastTimer;
function notify(text){
 $("#toast").textContent=text;
 clearTimeout(toastTimer);
 toastTimer=setTimeout(()=>$("#toast").textContent="",3000);
}
show("#menu",()=>$("#menu").setAttribute("aria-expanded",$("#nav").classList.toggle("visible")));
const filters=$("#filters");
function sheet(open){
 if(!filters)return;
 filters.classList.toggle("open",open);
 for(const el of [$("header"),$(".mast"),$(".job-alerts"),$(".results"),$("footer")])if(el)el.inert=open;
 if(open){filters.setAttribute("role","dialog");filters.setAttribute("aria-label","Job filters");$(".close").focus()}
 else {filters.removeAttribute("role");$("#showfilters").focus()}
}
show("#showfilters",()=>sheet(true));
show(".close",()=>sheet(false));
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&filters?.classList.contains("open"))sheet(false)});
if(filters){
 const desktop=matchMedia("(min-width:781px)");
 desktop.onchange=()=>sheet(false);
 filters.onchange=()=>{if(desktop.matches)$("#search").requestSubmit()};
 $(".sort select").onchange=()=>$("#search").requestSubmit();
 $("#search").addEventListener("formdata",event=>{
  for(const [k,v] of [...event.formData])if(!v)event.formData.delete(k);
 });
}
show("#copy",async()=>{
 try{await navigator.clipboard.writeText(location.href);notify("Link copied")}
 catch{window.prompt("Copy this link",location.href)}
});
const key="techhiring.in.saved";
// Carry existing bookmarks over once on browsers that used the original preview.
try {
 const legacy = "gradcircuit.saved";
 const previous = localStorage.getItem(legacy);
 if(previous !== null && localStorage.getItem(key) === null){
  localStorage.setItem(key,previous);
  localStorage.removeItem(legacy);
 }
} catch { /* Browsing also works with storage disabled. */ }
function saved(){
 try{
  const ids=JSON.parse(localStorage.getItem(key)||"[]");
  return Array.isArray(ids)?ids.filter(Number.isSafeInteger).slice(0,60):[];
 }catch{return []}
}
function mark(){
 const ids=saved();
 $("#count").hidden=!ids.length;
 $("#count").textContent=ids.length;
 document.querySelectorAll("[data-save]").forEach(b=>{
  b.hidden=false;
  const yes=ids.includes(+b.dataset.save);
  b.setAttribute("aria-pressed",yes);
  b.title=yes?"Remove bookmark":"Save job";
 });
}
let pending;
async function refresh(){
 mark();
 if(!$("#saved"))return;
 const ids=saved();
 $("#clear").hidden=!ids.length;
 $("#saved").textContent="Loading saved jobs…";
 pending?.abort();
 pending=new AbortController();
 try{
  const res=await fetch("/saved?ids="+ids.join(","),{signal:pending.signal});
  if(!res.ok)throw Error();
  $("#saved").innerHTML=await res.text();
  mark(); expiry();
 }catch(err){if(err.name!=="AbortError")$("#saved").textContent="Could not load bookmarks. Please refresh to retry."}
}
function write(ids){
 try{localStorage.setItem(key,JSON.stringify(ids));refresh();return true}
 catch{notify("Enable browser storage to save jobs.");return false}
}
document.addEventListener("click",e=>{
 const button=e.target.closest("[data-save]");
 if(!button)return;
 const id=+button.dataset.save,ids=saved(),remove=ids.includes(id);
 if(ids.length>=60&&!remove)return notify("Remove a bookmark before saving more than 60 jobs.");
 if(write(remove?ids.filter(i=>i!==id):[id,...ids]))notify(remove?"Removed from saved jobs":"Job saved on this device");
});
$("#clear")?.addEventListener("click",()=>{if(confirm("Remove all saved jobs from this device?"))write([])});
let timer;
function expiry(){
 clearTimeout(timer);
 const stops=[...document.querySelectorAll("[data-stop]")].map(el=>Date.parse(el.dataset.stop)).filter(Number.isFinite);
 if(stops.length){
  let remaining=Math.min(...stops)-Date.now();
  timer=setTimeout(()=>location.reload(),Math.max(1500,Math.min(remaining+500,2147483647)));
 }
}
window.addEventListener("storage",refresh);
window.addEventListener("pageshow",e=>{if(e.persisted)location.reload()});
refresh();expiry();
