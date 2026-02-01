(function(){
  const q = (s)=>document.querySelector(s);
  const ce = (t)=>document.createElement(t);

  const fix2 = (n)=> (Math.round((Number(n)||0)*100)/100).toFixed(2);
  const fix3 = (n)=> (Math.round((Number(n)||0)*1000)/1000).toFixed(3);

  function compute(tr, changedKey){
    const qtyEl = tr.querySelector('[data-k="qty"]');
    const rateEl = tr.querySelector('[data-k="rate"]');
    const amtEl = tr.querySelector('[data-k="amt"]');

    const qtyS = qtyEl.value.trim();
    const rateS = rateEl.value.trim();
    const amtS = amtEl.value.trim();

    const qty = qtyS === "" ? null : Number(qtyS);
    const rate = rateS === "" ? null : Number(rateS);
    const amt = amtS === "" ? null : Number(amtS);

    if(qty != null && rate != null && changedKey !== "amt"){
      amtEl.value = fix2(qty * rate);
    } else if(rate != null && amt != null && changedKey !== "qty"){
      if(rate !== 0) qtyEl.value = fix3(amt / rate);
    } else if(qty != null && amt != null && changedKey !== "rate"){
      if(qty !== 0) rateEl.value = fix2(amt / qty);
    }
  }

  function calcTotal(){
    const body=q('#itemsBody'); if(!body) return;
    let total=0;
    body.querySelectorAll('tr').forEach(tr=>{
      total += Number(tr.querySelector('[data-k="amt"]').value||0);
    });
    q('#totalVal').textContent = fix2(total);
  }

  function renumber(){
    const body=q('#itemsBody'); let i=1;
    body.querySelectorAll('tr').forEach(tr=> tr.querySelector('[data-k="sno"]').value=i++);
  }

  function addRow(){
    const body=q('#itemsBody');
    const tr=ce('tr');

    const tdS=ce('td'); const sno=ce('input'); sno.className='in'; sno.style.padding='8px 10px'; sno.dataset.k='sno'; sno.type='number'; sno.value=body.children.length+1; tdS.appendChild(sno);

    const tdP=ce('td'); const p=ce('input'); p.className='in'; p.style.padding='8px 10px'; p.dataset.k='p'; p.placeholder='Particulars'; p.value='Paddy Bales'; tdP.appendChild(p);

    const tdQ=ce('td'); const qty=ce('input'); qty.type='number'; qty.step='0.001'; qty.className='in'; qty.style.padding='8px 10px'; qty.dataset.k='qty'; tdQ.appendChild(qty);

    const tdR=ce('td'); const rate=ce('input'); rate.type='number'; rate.step='0.01'; rate.className='in'; rate.style.padding='8px 10px'; rate.dataset.k='rate'; tdR.appendChild(rate);

    const tdA=ce('td'); const amt=ce('input'); amt.type='number'; amt.step='0.01'; amt.className='in'; amt.style.padding='8px 10px'; amt.dataset.k='amt'; tdA.appendChild(amt);

    const tdX=ce('td'); const x=ce('button'); x.className='btn ghost'; x.textContent='×'; x.type='button';
    x.onclick=()=>{ tr.remove(); renumber(); calcTotal(); };
    tdX.appendChild(x);

    tr.append(tdS,tdP,tdQ,tdR,tdA,tdX);

    tr.addEventListener('input', (e)=>{
      const key = e.target && e.target.dataset ? e.target.dataset.k : null;
      if(key==="qty"||key==="rate"||key==="amt") compute(tr, key);
      calcTotal();
    });

    body.appendChild(tr);
    calcTotal();
  }

  document.addEventListener('DOMContentLoaded', ()=>{
    if(q('#itemsBody')){
      q('#addRowBtn').onclick=addRow;
      addRow();

      q('#saveBtn').onclick=async ()=>{
        const items=[];
        q('#itemsBody').querySelectorAll('tr').forEach(tr=>{
          items.push({
            s_no: tr.querySelector('[data-k="sno"]').value,
            particulars: tr.querySelector('[data-k="p"]').value,
            qty_qtl: tr.querySelector('[data-k="qty"]').value,
            rate: tr.querySelector('[data-k="rate"]').value,
            amount: tr.querySelector('[data-k="amt"]').value,
          });
        });

        const meta={
          account_no:q('#account_no').value,
          invoice_date:q('#invoice_date').value,
          customer_name:q('#customer_name').value,
          customer_email:q('#customer_email').value,
          pan_no:q('#pan_no') ? q('#pan_no').value : "",
        };

        const csrf=q('#csrfToken').value;

        const res=await fetch('/invoices/new',{
          method:'POST',
          headers:{'Content-Type':'application/json','X-CSRFToken':csrf},
          credentials:'same-origin',
          body: JSON.stringify({meta, items})
        });

        if(res.ok){
          const data=await res.json();
          if(data.redirect) location.href=data.redirect;
          return;
        }
        location.reload();
      };
    }
  });
})();
