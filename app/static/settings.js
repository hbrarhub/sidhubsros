(function(){
  const q=(s)=>document.querySelector(s);

  function getAnyCsrf(){
    const a=document.querySelector('#csrfToken');
    if(a && a.value) return a.value;
    const b=document.querySelector('input[name="csrf_token"]');
    return b ? b.value : null;
  }

  async function loadSettings(){
    const res = await fetch('/api/settings', {credentials:'same-origin'});
    if(!res.ok) return;
    const d = await res.json();
    q('#set_fixed_address').value = d.fixed_address || '';
    q('#set_fixed_gstin').value = d.fixed_gstin || '';
    q('#set_fixed_to_name').value = d.fixed_to_name || '';
    q('#set_fixed_hsn').value = d.fixed_hsn || '';
    if(q('#set_fixed_pan')) q('#set_fixed_pan').value = d.fixed_pan || '';
  }

  async function saveSettings(){
    const token = getAnyCsrf();
    const payload = {
      fixed_address: q('#set_fixed_address').value,
      fixed_gstin: q('#set_fixed_gstin').value,
      fixed_to_name: q('#set_fixed_to_name').value,
      fixed_hsn: q('#set_fixed_hsn').value,
      fixed_pan: (q('#set_fixed_pan')?q('#set_fixed_pan').value:''),
    };
    const res = await fetch('/api/settings', {
      method:'POST',
      headers:{
        'Content-Type':'application/json',
        ...(token ? {'X-CSRFToken': token} : {})
      },
      credentials:'same-origin',
      body: JSON.stringify(payload)
    });
    if(res.ok){
      closeModal();
    } else {
      alert('Failed to save settings');
    }
  }

  function openModal(){
    const m=q('#settingsModal'); if(!m) return;
    m.classList.add('open');
    m.setAttribute('aria-hidden','false');
    loadSettings();
  }
  function closeModal(){
    const m=q('#settingsModal'); if(!m) return;
    m.classList.remove('open');
    m.setAttribute('aria-hidden','true');
  }

  document.addEventListener('DOMContentLoaded', ()=>{
    const openBtn=q('#openSettingsBtn');
    const closeBtn=q('#closeSettingsBtn');
    const saveBtn=q('#saveSettingsBtn');
    const modal=q('#settingsModal');
    if(openBtn) openBtn.addEventListener('click', openModal);
    if(closeBtn) closeBtn.addEventListener('click', closeModal);
    if(saveBtn) saveBtn.addEventListener('click', saveSettings);
    if(modal) modal.addEventListener('click', (e)=>{ if(e.target===modal) closeModal(); });
    document.addEventListener('keydown', (e)=>{ if(e.key==='Escape') closeModal(); });
  });
})();
