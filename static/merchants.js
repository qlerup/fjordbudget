'use strict';
const transactionRows=$('transactionRows');
const incompleteTransactionRows=$('incompleteTransactionRows');
let merchantChoices=[], merchantChoicesSource='', merchantActive=-1, categoryActive=-1;
const categoriesAwaitingMerchantChoice=new Set();

function normalizedSearch(value){return String(value || '').toLocaleLowerCase('da').trim();}
function merchantChoice(name){return merchantChoices.find(item=>normalizedSearch(item.name)===normalizedSearch(name));}
function syncMerchantFixedControl(name){
  const value=String(name || '').trim(), existing=merchantChoice(value), creating=!!value && !existing;
  $('merchantFixedRow').hidden=!creating;
  if(!creating)$('merchantFixed').checked=false;
}

function renderChoiceList(containerId, emptyId, items, search, selected, activeIndex, formatter){
  const container=$(containerId), needle=normalizedSearch(search);
  const filtered=items.filter(item=>normalizedSearch(item.name).includes(needle));
  container.replaceChildren();
  filtered.forEach((item,index)=>{
    const button=document.createElement('button');
    button.type='button';
    button.className='choice-option'+(item.name===selected?' selected':'')+(index===activeIndex?' active':'');
    button.dataset.value=item.name;
    button.setAttribute('role','option');
    button.setAttribute('aria-selected',String(item.name===selected));
    const content=formatter(item);
    if(typeof content==='string')button.textContent=content;
    else button.append(...content);
    container.append(button);
  });
  $(emptyId).hidden=filtered.length>0;
  return filtered;
}

async function loadMerchantChoices(){
  const requested=source;
  if(merchantChoicesSource===requested && merchantChoices.length)return merchantChoices;
  const result=await api('/api/merchants?source='+encodeURIComponent(requested));
  if(requested!==source)return [];
  const byName=new Intl.Collator('da-DK',{sensitivity:'base',numeric:true});
  merchantChoices=result.items.sort((a,b)=>byName.compare(a.name,b.name));
  merchantChoicesSource=requested;
  return merchantChoices;
}
function renderMerchantChoices(){
  merchantActive=-1;
  const selected=$('merchantForm').dataset.selected || '';
  renderChoiceList('merchantOptions','merchantEmpty',merchantChoices,$('merchantName').value,selected,merchantActive,item=>{
    const name=document.createElement('span');name.textContent=item.name;
    const meta=document.createElement('small');meta.textContent=(item.uses===1?'Brugt 1 gang':`Brugt ${item.uses} gange`)+(item.adjustable===false?' · Fast udgift':'');
    return [name,meta];
  });
}
function renderCategoryChoices(){
  const selected=$('categoryPickerForm').dataset.category || '';
  const items=(config?.categories || []).map(name=>({name}));
  const search=$('categorySearch').value.trim();
  const filtered=renderChoiceList('categoryOptions','categoryPickerEmpty',items,search,selected,categoryActive,item=>item.name);
  const exact=items.some(item=>normalizedSearch(item.name)===normalizedSearch(search));
  const canCreate=search.length>0 && search.length<=60 && !exact && !/[\u0000-\u001f\u007f]/.test(search);
  if(canCreate){
    const create=document.createElement('button');
    create.type='button';
    create.className='choice-create-option';
    create.dataset.createCategory=search;
    const plus=document.createElement('span');plus.className='choice-create-plus';plus.textContent='+';
    const label=document.createElement('span');label.textContent=`Opret “${search}”`;
    create.append(plus,label);
    $('categoryOptions').append(create);
  }
  $('categoryPickerEmpty').hidden=filtered.length>0 || canCreate;
}
function moveActive(inputId, optionsId, direction, kind){
  const options=Array.from($(optionsId).querySelectorAll('.choice-option'));
  if(!options.length)return;
  if(kind==='merchant')merchantActive=(merchantActive+direction+options.length)%options.length;
  else categoryActive=(categoryActive+direction+options.length)%options.length;
  const active=kind==='merchant'?merchantActive:categoryActive;
  options.forEach((option,index)=>option.classList.toggle('active',index===active));
  options[active].scrollIntoView({block:'nearest'});
  $(inputId).setAttribute('aria-activedescendant',options[active].id || '');
}
function chooseActive(optionsId, kind){
  const active=kind==='merchant'?merchantActive:categoryActive;
  const options=Array.from($(optionsId).querySelectorAll('.choice-option'));
  options[active]?.click();
}

async function handleTransactionEdit(event){
  const merchantButton=event.target.closest('[data-edit-merchant]');
  if(merchantButton){
    $('merchantForm').dataset.transaction=merchantButton.dataset.editMerchant;
    $('merchantForm').dataset.selected=merchantButton.dataset.merchant || '';
    $('merchantBankText').textContent=merchantButton.dataset.description || '';
    $('merchantName').value=merchantButton.dataset.merchant || '';
    $('merchantRemember').checked=true;
    $('merchantFixed').checked=false;
    $('merchantFixedRow').hidden=true;
    showError('merchantError','');
    try{await loadMerchantChoices();syncMerchantFixedControl($('merchantName').value);}catch(error){merchantChoices=[];syncMerchantFixedControl($('merchantName').value);showError('merchantError','Kunne ikke hente eksisterende forhandlere. Du kan stadig skrive en ny.');}
    renderMerchantChoices();
    $('merchantDialog').showModal();
    $('merchantName').focus();
    return;
  }
  const categoryButton=event.target.closest('[data-edit-category]');
  if(categoryButton){
    $('categoryPickerForm').dataset.transaction=categoryButton.dataset.editCategory;
    $('categoryPickerForm').dataset.category=categoryButton.dataset.category || '';
    $('categoryPickerContext').textContent=categoryButton.dataset.description || '';
    $('categorySearch').value='';
    categoryActive=-1;
    showError('categoryPickerError','');
    renderCategoryChoices();
    $('categoryDialog').showModal();
    $('categorySearch').focus();
  }
}
transactionRows.addEventListener('click',handleTransactionEdit);
incompleteTransactionRows.addEventListener('click',handleTransactionEdit);

$('merchantName').addEventListener('input',()=>{renderMerchantChoices();syncMerchantFixedControl($('merchantName').value);});
$('merchantOptions').addEventListener('click',event=>{
  const option=event.target.closest('.choice-option');if(!option)return;
  $('merchantName').value=option.dataset.value;
  $('merchantForm').dataset.selected=option.dataset.value;
  syncMerchantFixedControl(option.dataset.value);
  renderMerchantChoices();
  $('merchantName').focus();
});
$('merchantName').addEventListener('keydown',event=>{
  if(event.key==='ArrowDown'){event.preventDefault();moveActive('merchantName','merchantOptions',1,'merchant');}
  else if(event.key==='ArrowUp'){event.preventDefault();moveActive('merchantName','merchantOptions',-1,'merchant');}
  else if(event.key==='Enter' && merchantActive>=0){event.preventDefault();chooseActive('merchantOptions','merchant');}
});
$('merchantForm').addEventListener('submit',async event=>{
  event.preventDefault();
  const form=event.currentTarget, button=event.submitter;
  button.disabled=true;showError('merchantError','');
  try{
    const merchant=$('merchantName').value.trim();
    const remember=$('merchantRemember').checked;
    const existing=merchantChoice(merchant);
    const body={merchant,remember};
    if(merchant && !existing)body.adjustable=!$('merchantFixed').checked;
    const result=await api(`/api/transactions/${form.dataset.transaction}/merchant`,{
      method:'PATCH',body:JSON.stringify(body),
    });
    $('merchantDialog').close();
    merchantChoicesSource='';
    const matches=result.updated-1;
    const message=merchant?`Forhandler gemt: ${merchant}`:'Forhandler fjernet';
    toast(matches>0?`${message} · ${matches} andre posteringer opdateret`:message);
    await refresh();
    if($('incompleteTransactionsDialog').open)await loadIncompleteTransactions();
    if(view==='savings')await loadSavings();
  }catch(error){showError('merchantError',error.message);}
  finally{button.disabled=false;}
});
$('clearMerchant').addEventListener('click',()=>{
  $('merchantName').value='';
  $('merchantRemember').checked=true;
  $('merchantFixed').checked=false;
  $('merchantFixedRow').hidden=true;
  $('merchantForm').requestSubmit($('saveMerchant'));
});

$('categorySearch').addEventListener('input',()=>{categoryActive=-1;renderCategoryChoices();});
$('categoryOptions').addEventListener('click',async event=>{
  const create=event.target.closest('[data-create-category]');
  if(create){
    const name=create.dataset.createCategory.trim();
    create.disabled=true;showError('categoryPickerError','');
    try{
      const result=await api('/api/categories',{method:'POST',body:JSON.stringify({name})});
      categoriesAwaitingMerchantChoice.add(name);
      config.categories=result.items.map(item=>item.name);
      config.colors=result.items.map(item=>item.color);
      const selectedFilter=$('categoryFilter').value;
      $('categoryFilter').innerHTML='<option value="">Alle kategorier</option>'+config.categories.map(category=>`<option>${esc(category)}</option>`).join('');
      if(config.categories.includes(selectedFilter))$('categoryFilter').value=selectedFilter;
      $('categoryPickerForm').dataset.category=name;
      $('categorySearch').value=name;
      categoryActive=-1;
      renderCategoryChoices();
      toast(`Kategorien “${name}” er oprettet og valgt`);
    }catch(error){showError('categoryPickerError',error.message);}
    finally{create.disabled=false;}
    return;
  }
  const option=event.target.closest('.choice-option');if(!option)return;
  $('categoryPickerForm').dataset.category=option.dataset.value;
  $('categorySearch').value=option.dataset.value;
  categoryActive=-1;
  renderCategoryChoices();
});
$('categorySearch').addEventListener('keydown',event=>{
  if(event.key==='ArrowDown'){event.preventDefault();moveActive('categorySearch','categoryOptions',1,'category');}
  else if(event.key==='ArrowUp'){event.preventDefault();moveActive('categorySearch','categoryOptions',-1,'category');}
  else if(event.key==='Enter' && categoryActive>=0){event.preventDefault();chooseActive('categoryOptions','category');}
});
$('categoryPickerForm').addEventListener('submit',async event=>{
  event.preventDefault();
  const form=event.currentTarget, button=event.submitter;
  const category=form.dataset.category;
  if(!category || !(config?.categories || []).includes(category)){
    showError('categoryPickerError','Vælg en kategori fra listen.');
    return;
  }
  button.disabled=true;showError('categoryPickerError','');
  try{
    const result=await api('/api/transactions/'+form.dataset.transaction,{method:'PATCH',body:JSON.stringify({category})});
    $('categoryDialog').close();
    toast(`Kategori gemt · ${result.updated} posteringer opdateret. Huskes fremover.`);
    await refresh();
    if($('incompleteTransactionsDialog').open)await loadIncompleteTransactions();
    if(categoriesAwaitingMerchantChoice.has(category)){
      $('categoryMerchantForm').dataset.category=category;
      $('categoryMerchantContext').textContent=`Skal du kunne vælge forhandler på posteringer i “${category}”? Valget gælder hele kategorien og kan ændres under Kategorier.`;
      showError('categoryMerchantError','');
      $('categoryMerchantDialog').showModal();
    }
  }catch(error){showError('categoryPickerError',error.message);}
  finally{button.disabled=false;}
});

$('categoryMerchantForm').addEventListener('submit',async event=>{
  event.preventDefault();
  const form=event.currentTarget, name=form.dataset.category;
  const requiresMerchant=event.submitter.value==='yes';
  const buttons=Array.from(form.querySelectorAll('button'));
  buttons.forEach(button=>button.disabled=true);
  showError('categoryMerchantError','');
  try{
    await api('/api/categories',{method:'PATCH',body:JSON.stringify({name,requires_merchant:requiresMerchant})});
    categoriesAwaitingMerchantChoice.delete(name);
    $('categoryMerchantDialog').close();
    await refresh();
    if($('incompleteTransactionsDialog').open)await loadIncompleteTransactions();
    toast(requiresMerchant?'Forhandler er slået til for kategorien':'Kategorien bruges uden forhandler');
  }catch(error){showError('categoryMerchantError',error.message);}
  finally{buttons.forEach(button=>button.disabled=false);}
});


async function loadMerchantLibrary(){
  showError('merchantLibraryError','');
  const result=await api('/api/merchant-library?source='+encodeURIComponent(source));
  const mergeForm=$('communityMergeForm');
  const candidates=result.merge_candidates || {};
  const names=Object.keys(candidates);
  mergeForm.hidden=!names.length;
  const server=$('mergeServer'),local=$('mergeLocal');
  server.replaceChildren(...names.map(name=>new Option(name,name)));
  server.onchange=()=>{
    local.replaceChildren(...(candidates[server.value] || []).map(name=>new Option(name,name)));
  };
  server.onchange();
  $('merchantLibraryCount').textContent=result.items.length;
  const library=$('merchantLibrary');
  const expanded=new Set(library.dataset.source===source
    ? Array.from(library.querySelectorAll('details.merchant-rules[open]'),el=>el.closest('article').dataset.libraryMerchant)
    : []);
  library.dataset.source=source;
  function merchantCard(item){
    const totals=Object.entries(item.spent || {}).sort(([a],[b])=>a.localeCompare(b));
    const spent=totals.length?totals.map(([currency,total])=>money(total,currency,2)).join(' + '):money(0);
    const rules=item.rules.map(rule=>{
      const normalized=rule.bank_text===rule.title?'':`<small>Gemt mønster: ${esc(rule.title)}</small>`;
      return `<div class="merchant-rule-row"><div><strong>${esc(rule.bank_text)}</strong>${normalized}</div><button type="button" class="text-button merchant-rule-delete" data-delete-merchant-rule="${esc(rule.title)}" data-rule-merchant="${esc(item.name)}" aria-label="Slet banktekst ${esc(rule.bank_text)}">Slet banktekst</button></div>`;
    }).join('');
    const shared=item.shared_rules || [];
    const count=item.rules.length+shared.length;
    const bankTexts=count?`<details class="merchant-rules" ${expanded.has(item.name)?'open':''}><summary>Banktekster (${count})</summary>${rules}${shared.length?`<p class="small muted">Fælles banktekster</p><ul>${shared.map(text=>`<li>${esc(text)}</li>`).join('')}</ul>`:''}</details>`:'';
    return `<article class="merchant-library-card" data-library-merchant="${esc(item.name)}"><div class="merchant-library-head"><div><h3>${esc(item.name)}</h3><p>Brugt i alt <strong>${esc(spent)}</strong></p><p>${item.transactions} ${item.transactions===1?'postering':'posteringer'} · ${item.rule_count} ${item.rule_count===1?'gemt banktekst':'gemte banktekster'}${item.adjustable===false?' · Fast udgift':''}</p></div><div class="merchant-library-actions"><label class="merchant-fixed-toggle"><input type="checkbox" data-merchant-fixed="${esc(item.name)}" ${item.adjustable===false?'checked':''}><span>Fast udgift</span></label><button type="button" ${!item.transactions && !item.rules.length?'hidden':''} class="button quiet merchant-delete-button" data-delete-library-merchant="${esc(item.name)}">Slet forhandler</button></div></div>${bankTexts}${item.transactions?`<details class="merchant-postings" data-source="${esc(source)}"><summary>Posteringer (${item.transactions})</summary><div data-posting-list></div><button type="button" class="button quiet" data-more-postings hidden>Vis flere</button><p class="small" role="status"></p></details>`:''}</article>`;
  }
  $('unusedMerchantCards').innerHTML=result.items.filter(item=>item.transactions===0).map(merchantCard).join('');
  $('usedMerchants').innerHTML=result.items.length?result.items.filter(item=>item.transactions>0).map(merchantCard).join(''):'<div class="empty-state"><svg><use href="#icon-store"/></svg><h3>Ingen forhandlere endnu</h3><p>Når du tilknytter forhandlere til posteringer, vises de her.</p></div>';
  filterMerchantLibrary();
}
async function loadMerchantPostings(details){
  if(details.dataset.loading)return;
  details.dataset.loading='1';
  const page=Number(details.dataset.page || 0)+1;
  const more=details.querySelector('[data-more-postings]'),status=details.querySelector('[role=status]');
  more.disabled=true;status.textContent='Henter posteringer…';
  try{
    const params=new URLSearchParams({source:details.dataset.source,merchant:details.closest('article').dataset.libraryMerchant,page});
    const result=await api('/api/merchant-library/transactions?'+params);
    const list=details.querySelector('[data-posting-list]');
    for(const row of result.items){
      const entry=document.createElement('div');entry.className='merchant-rule-row';
      const copy=document.createElement('div'),text=document.createElement('strong'),meta=document.createElement('small');
      text.textContent=row.description;
      meta.textContent=[row.booked_on.split('-').reverse().join('.'),row.account,row.category].join(' · ');
      copy.append(text,meta);
      const amount=document.createElement('strong');amount.textContent=money(row.amount,row.currency,2);
      entry.append(copy,amount);list.append(entry);
    }
    details.dataset.page=String(page);
    more.hidden=!result.has_more;
    more.textContent='Vis flere';
    status.textContent=list.childElementCount?'':'Ingen posteringer.';
  }catch(error){status.textContent=error.message;more.hidden=false;more.textContent='Prøv igen';}
  finally{delete details.dataset.loading;more.disabled=false;}
}
$('merchantLibrary').addEventListener('toggle',event=>{
  const details=event.target;
  if(details.matches('.merchant-postings') && details.open && !details.dataset.page)loadMerchantPostings(details);
},true);
$('merchantLibrary').addEventListener('click',event=>{
  const button=event.target.closest('[data-more-postings]');
  if(button)loadMerchantPostings(button.closest('details'));
});
function filterMerchantLibrary(){
  const query=normalizedSearch($('merchantLibrarySearch').value);
  const cards=$('merchantLibrary').querySelectorAll('[data-library-merchant]');
  let matches=0;
  for(const card of cards){
    card.hidden=!normalizedSearch(card.dataset.libraryMerchant).includes(query);
    if(!card.hidden)matches++;
  }
  const group=$('unusedMerchants');
  const unusedMatches=$('unusedMerchantCards').querySelectorAll('[data-library-merchant]:not([hidden])').length;
  group.hidden=unusedMatches===0;
  $('unusedMerchantCount').textContent=String(unusedMatches);
  if(query){
    if(group.dataset.beforeSearch===undefined)group.dataset.beforeSearch=String(group.open);
    group.open=unusedMatches>0;
  }else if(group.dataset.beforeSearch!==undefined){
    group.open=group.dataset.beforeSearch==='true';
    delete group.dataset.beforeSearch;
  }
  $('merchantLibraryCount').textContent=String(matches);
  $('merchantSearchEmpty').hidden=!query || !cards.length || matches>0;
}
$('merchantLibrarySearch').addEventListener('input',filterMerchantLibrary);
window.loadMerchantLibrary=loadMerchantLibrary;
$('communityMergeForm').addEventListener('submit',async event=>{
  event.preventDefault();
  const button=event.submitter;button.disabled=true;
  try{
    await api('/api/merchant-library/merge',{method:'POST',body:JSON.stringify({server:$('mergeServer').value,local:$('mergeLocal').value})});
    merchantChoicesSource='';await loadMerchantLibrary();await refresh();toast('Forhandlerne er flettet lokalt');
  }catch(error){showError('merchantLibraryError',error.message);}
  finally{button.disabled=false;}
});

$('merchantLibrary').addEventListener('change',async event=>{
  const toggle=event.target.closest('[data-merchant-fixed]');if(!toggle)return;
  const checked=toggle.checked;
  toggle.disabled=true;showError('merchantLibraryError','');
  try{
    await api('/api/merchant-library?source='+encodeURIComponent(source),{
      method:'PATCH',
      body:JSON.stringify({merchant:toggle.dataset.merchantFixed,adjustable:!checked}),
    });
    merchantChoicesSource='';
    await loadMerchantLibrary();
    toast(checked?'Forhandleren er markeret som fast udgift':'Forhandleren kan nu bruges i besparelsesforslag');
  }catch(error){
    toggle.checked=!checked;
    showError('merchantLibraryError',error.message);
  }finally{toggle.disabled=false;}
});

$('merchantLibrary').addEventListener('click',event=>{
  const rule=event.target.closest('[data-delete-merchant-rule]');
  if(rule){
    $('merchantDeleteForm').dataset.mode='rule';
    $('merchantDeleteForm').dataset.title=rule.dataset.deleteMerchantRule;
    $('merchantDeleteForm').dataset.merchant='';
    $('merchantDeleteTitle').textContent='Slet gemt banktekst?';
    $('merchantDeleteText').textContent=`Bankteksten fjernes fra “${rule.dataset.ruleMerchant}”. Eksisterende posteringer beholder deres forhandler, men denne tekst genkendes ikke automatisk fremover.`;
    $('confirmMerchantDelete').textContent='Slet banktekst';
    showError('merchantDeleteError','');
    $('merchantDeleteDialog').showModal();
    return;
  }
  const merchant=event.target.closest('[data-delete-library-merchant]');
  if(merchant){
    $('merchantDeleteForm').dataset.mode='merchant';
    $('merchantDeleteForm').dataset.merchant=merchant.dataset.deleteLibraryMerchant;
    $('merchantDeleteForm').dataset.title='';
    $('merchantDeleteTitle').textContent='Slet hele forhandleren?';
    $('merchantDeleteText').textContent=`“${merchant.dataset.deleteLibraryMerchant}” fjernes sammen med alle gemte banktekster. Forhandlernavnet fjernes også fra eksisterende posteringer.`;
    $('confirmMerchantDelete').textContent='Slet forhandler';
    showError('merchantDeleteError','');
    $('merchantDeleteDialog').showModal();
  }
});

$('merchantDeleteForm').addEventListener('submit',async event=>{
  event.preventDefault();
  const form=event.currentTarget, button=$('confirmMerchantDelete');
  button.disabled=true;showError('merchantDeleteError','');
  try{
    const body=form.dataset.mode==='rule'?{title:form.dataset.title}:{merchant:form.dataset.merchant};
    const result=await api('/api/merchant-library?source='+encodeURIComponent(source),{method:'DELETE',body:JSON.stringify(body)});
    $('merchantDeleteDialog').close();
    merchantChoicesSource='';
    await loadMerchantLibrary();
    await refresh();
    if(view==='merchants')setView('merchants');
    toast(form.dataset.mode==='rule'?'Bankteksten er slettet':`Forhandleren er slettet · ${result.cleared_transactions} posteringer opdateret`);
  }catch(error){showError('merchantDeleteError',error.message);}
  finally{button.disabled=false;}
});
