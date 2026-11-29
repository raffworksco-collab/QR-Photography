const guestPicker=document.getElementById("guest-file");
guestPicker.onchange=()=>document.getElementById("picked-name").textContent=guestPicker.files[0]?.name || "＋ Choose your photo";
document.getElementById("submission").onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget, file = document.getElementById("guest-file").files[0];
  if (!file) return;
  const status = document.getElementById("receipt"), url = URL.createObjectURL(file);
  form.querySelector("button").disabled = true;
  try {
    status.textContent = "Preparing your photo…";
    const image = new Image(); image.src = url; await image.decode();
    const scale = Math.min(1, 2000 / Math.max(image.width,image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1,Math.round(image.width*scale)); canvas.height = Math.max(1,Math.round(image.height*scale));
    canvas.getContext("2d").drawImage(image,0,0,canvas.width,canvas.height);
    const blob = await new Promise(resolve => canvas.toBlob(resolve,"image/jpeg",.87));
    if (!blob) throw Error("Choose another photo and try again.");
    status.textContent = "Sending for review…";
    const response = await fetch("./api/guest-upload",{method:"POST",headers:{"Content-Type":"image/jpeg"},body:blob});
    const result = await response.json();
    if (!response.ok) throw Error(result.error);
    status.textContent = (result.duplicate ? "Already received · " : "Sent for review · ") + result.code;
    document.getElementById("received-code").textContent=status.textContent;
    document.getElementById("received-dialog").showModal();
    form.reset(); guestPicker.onchange();
  } catch(error) { status.textContent = "Upload failed. "+error.message+" Try again."; }
  finally { URL.revokeObjectURL(url); form.querySelector("button").disabled = false; }
};