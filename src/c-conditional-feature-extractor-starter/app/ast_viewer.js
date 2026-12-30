// AST_VIEWER_API_VERSION: 3
// Bộ điều khiển cây SVG offline: zoom, kéo, đọc rõ và xuất ảnh.
(() => {
  'use strict';
  const viewer = document.getElementById('viewer');
  const svg = document.getElementById('tree-svg');
  const status = document.getElementById('status');
  // Sự kiện trong iframe không truyền lên trang Streamlit. Chỉ đóng bộ chọn
  // đang mở, để chính thao tác này vẫn kéo cây hoặc bấm được thanh công cụ.
  function dismissBranchPicker() {
    if (window.parent === window) return;
    let page;
    try {
      page = window.parent.document;
    } catch {
      return; // Trình duyệt có thể cô lập iframe khác nguồn.
    }
    const trigger = page.querySelector(
      '[class*="st-key-popover_ast_branches_"] button[data-testid="stPopoverButton"][aria-expanded="true"]'
    );
    trigger?.click();
  }
  document.addEventListener('pointerdown', dismissBranchPicker, true);

  let W = Number(viewer.dataset.width), H = Number(viewer.dataset.height);
  // Kích thước cây SVG gốc dùng để xuất ảnh, không phụ thuộc mức zoom đang xem.
  const original = {x:0,y:0,w:W,h:H};
  let box = {...original}, pan = null;
  // Mở toàn bộ cây trong vùng xem; chỉ zoom lớn khi người dùng yêu cầu.
  let mode = 'fit';
  const zoomLevel = document.getElementById('zoom-level');
  const hint = viewer.dataset.orientation==='compact' ? 'Lăn chuột để cuộn · Ctrl + lăn chuột để zoom · Kéo để di chuyển' : 'Vừa khung: xem toàn cây · Lăn chuột để zoom · Kéo để di chuyển';
  const viewport = () => ({w:Math.max(1,svg.clientWidth),h:Math.max(1,svg.clientHeight)});
  function apply() {
    svg.setAttribute('viewBox', `${box.x} ${box.y} ${box.w} ${box.h}`);
    zoomLevel.textContent = `${Math.round(100*viewport().w/box.w)}%`;
  }
  // Vừa khung: mở rộng viewBox theo tỷ lệ khung để không bị dồn về một dải nhỏ.
  function fitBox() {
    const v=viewport(), scale=Math.min(v.w/W,v.h/H,1);
    const w=v.w/scale,h=v.h/scale;
    return {x:(W-w)/2,y:(H-h)/2,w,h};
  }
  function fit() { mode='fit';box=fitBox();apply(); }
  // Đọc rõ: nếu cây quá rộng, mở ở tỷ lệ 100% quanh nút gốc; không ép vừa khung.
  // Cây nhỏ vẫn hiện toàn bộ, không tự phóng lớn hơn 100%.
  function readable() {
    mode='readable';
    const v=viewport();
    if(Math.min(v.w/W,v.h/H)>=0.88){box=fitBox();apply();return;}
    const root=svg.querySelector('g.node');
    const tr=root?.transform.baseVal.getItem(0).matrix;
    const rx=tr?.e??W/2,ry=tr?.f??H/2;
    const horizontal=viewer.dataset.orientation==='horizontal';
    const compact=viewer.dataset.orientation==='compact';
    const w=v.w,h=v.h;
    function clampStart(value, size, extent) {
      return extent<=size?(extent-size)/2:Math.max(0,Math.min(extent-size,value));
    }
    box={x:clampStart(rx-w*((horizontal || compact) ? 0.18 : 0.5),w,W),
         y:clampStart(ry-h*(horizontal ? 0.5 : 0.15),h,H),w,h};
    apply();
  }
  // Tọa độ con trỏ được đổi từ pixel sang tọa độ SVG trước khi zoom hoặc kéo.
  function point(x,y) { return new DOMPoint(x,y).matrixTransform(svg.getScreenCTM().inverse()); }
  function zoom(factor, x, y) {
    const nextW = box.w * factor, scale=viewport().w/nextW;
    if (scale < Math.min(0.015,viewport().w/W/4) || scale > 6) return;
    mode='manual';
    box.x = x + (box.x-x)*factor;
    box.y = y + (box.y-y)*factor;
    box.w = nextW; box.h *= factor;
    apply();
  }
  function centerZoom(factor) { zoom(factor,box.x+box.w/2,box.y+box.h/2); }
  // Cập nhật khi đổi kích thước iframe; giữ tâm và tỷ lệ nếu đã điều chỉnh tay.
  let lastViewport=viewport();
  new ResizeObserver(()=>{
    const v=viewport();
    if(mode==='fit') fit();
    else if(mode==='readable') readable();
    else {
      const scale=lastViewport.w/box.w,cx=box.x+box.w/2,cy=box.y+box.h/2;
      const w=v.w/scale,h=v.h/scale;
      box={x:cx-w/2,y:cy-h/2,w,h};apply();
    }
    lastViewport=v;
  }).observe(svg);
  // Hoán đổi nội dung hai sơ đồ, giữ nguyên phần tử SVG để zoom và kéo vẫn hoạt động.
  const toggle = document.getElementById('focus-branches');
  const template = document.getElementById('alt-tree');
  let focused = false;
  const help = () => focused ? 'Chỉ hiện các nhánh và điều kiện · Chọn Cây đầy đủ để xem các nút còn lại' : hint;
  if (toggle && template) {
    const other = template.content.querySelector('svg');
    toggle.onclick = () => {
      const old = [...svg.childNodes];
      svg.replaceChildren(...other.childNodes);
      other.replaceChildren(...old);
      for (const key of ['width', 'height']) {
        const value = svg.getAttribute(key);
        svg.setAttribute(key, other.getAttribute(key));
        other.setAttribute(key, value);
        viewer.dataset[key] = svg.getAttribute(key);
      }
      W = Number(viewer.dataset.width);
      H = Number(viewer.dataset.height);
      focused = !focused;
      const count = svg.querySelectorAll('g.node').length;
      document.getElementById('info').textContent = count + (focused ? ' nút · Bản rút gọn' : ' nút cú pháp');
      toggle.textContent = focused ? 'Cây đầy đủ' : 'Gọn nhánh';
      toggle.title = focused ? 'Khôi phục mọi nút đã chọn' : 'Xem riêng các cấu trúc rẽ nhánh và điều kiện';
      status.textContent = help();
      fit();
    };
  }
  // Lần đầu hiển thị toàn cây, không cắt nhánh ở mức zoom 100%.
  fit();
  status.textContent=hint;
  // Lăn chuột: phóng to/thu nhỏ quanh vị trí con trỏ.
  svg.addEventListener('wheel', e => {
    e.preventDefault();
    // Ở cây phân cấp, lăn chuột thường để xem các hàng; Ctrl/lăn chuột để zoom.
    if(viewer.dataset.orientation==='compact' && !e.ctrlKey && !e.metaKey) {
      mode='manual';
      const scale=viewport().w/box.w;
      box.y+=e.deltaY/scale;box.x+=e.deltaX/scale;
      apply();return;
    }
    const p=point(e.clientX,e.clientY);
    zoom(Math.exp(Math.max(-450,Math.min(450,e.deltaY))*0.0015),p.x,p.y);
  },{passive:false});
  svg.addEventListener('pointerdown', e => {
    if(e.button!==0)return;
    mode='manual';
    const matrix=svg.getScreenCTM().inverse();
    pan={id:e.pointerId,matrix,initial:{...box},p:new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix)};
    svg.setPointerCapture(e.pointerId);svg.classList.add('dragging');
  });
  svg.addEventListener('pointermove', e => {
    if(!pan || pan.id!==e.pointerId)return;
    const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(pan.matrix);
    box={...pan.initial,x:pan.initial.x+pan.p.x-p.x,y:pan.initial.y+pan.p.y-p.y};apply();
  });
  const end=()=>{pan=null;svg.classList.remove('dragging');};
  svg.addEventListener('pointerup',end);svg.addEventListener('pointercancel',end);svg.addEventListener('lostpointercapture',end);
  document.getElementById('zoom-in').onclick=()=>centerZoom(0.8);
  document.getElementById('zoom-out').onclick=()=>centerZoom(1.25);
  document.getElementById('fit').onclick=fit;
  document.getElementById('readable').onclick=readable;
  // Xuất toàn bộ cây chứ không chỉ phần đang nằm trong khung nhìn.
  function serialized(){
    const copy=svg.cloneNode(true);
    copy.removeAttribute('class');copy.setAttribute('viewBox',`0 0 ${W} ${H}`);
    copy.setAttribute('width',W);copy.setAttribute('height',H);
    // Thêm nền trắng vào bản xuất để dùng trong báo cáo, không làm đổi cây đang xem.
    const rect=document.createElementNS('http://www.w3.org/2000/svg','rect');
    rect.setAttribute('width',W);rect.setAttribute('height',H);rect.setAttribute('fill','#ffffff');
    copy.insertBefore(rect,copy.querySelector('path.edge') || copy.querySelector('g.node'));
    return new XMLSerializer().serializeToString(copy);
  }
  function download(blob,ext,reduced=focused){
    const url=URL.createObjectURL(blob),a=document.createElement('a');
    a.href=url;a.download=`${viewer.dataset.file}_ast${reduced ? '_rut_gon' : ''}.${ext}`;document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  document.getElementById('svg-download').onclick=()=>download(new Blob([serialized()],{type:'image/svg+xml;charset=utf-8'}),'svg');
  document.getElementById('png-download').onclick=()=>{
    // Giới hạn kích thước canvas với cây lớn; SVG vẫn là ảnh vector rõ nét khi phóng to.
    const reduced = focused;
    const scale=Math.min(2,10000/W,10000/H,Math.sqrt(24000000/(W*H)));
    if(scale<0.2){status.textContent='Cây quá lớn để xuất PNG rõ nét. Hãy tải SVG hoặc chọn một nhánh nhỏ hơn.';return;}
    const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.floor(W*scale));canvas.height=Math.max(1,Math.floor(H*scale));
    const img=new Image(),url=URL.createObjectURL(new Blob([serialized()],{type:'image/svg+xml;charset=utf-8'}));
    img.onload=()=>{
      const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);
      ctx.drawImage(img,0,0,canvas.width,canvas.height);URL.revokeObjectURL(url);
      canvas.toBlob(blob=>{if(blob){download(blob,'png',reduced);status.textContent=help();}else{status.textContent='Không thể xuất PNG. Hãy thử SVG.';}},'image/png');
    };
    img.onerror=()=>{URL.revokeObjectURL(url);status.textContent='Không thể tạo ảnh PNG. Hãy tải SVG.';};
    img.src=url;
  };
})();
