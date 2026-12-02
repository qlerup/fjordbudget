'use strict';
let savingsGoals=[], savingsAccounts=[], savingsGeneration=0, savingsLoadedScope='', savingsPeriodInitialized=false;

function savingsIsoDate(value){
  const year=value.getFullYear(), month=String(value.getMonth()+1).padStart(2,'0'), day=String(value.getDate()).padStart(2,'0');
  return year+'-'+month+'-'+day;
}
function ensureSavingsPeriod(){
  if(savingsPeriodInitialized && $('savingsPeriodFrom').value && $('savingsPeriodTo').value)return;
  const now=new Date(), firstThisMonth=new Date(now.getFullYear(),now.getMonth(),1);
  const end=new Date(firstThisMonth.getTime()-86400000);
  const start=new Date(end.getFullYear(),end.getMonth(),1);
  $('savingsPeriodFrom').value=savingsIsoDate(start);
  $('savingsPeriodTo').value=savingsIsoDate(end);
  savingsPeriodInitialized=true;
}
function savingsScope(){
  ensureSavingsPeriod();
  const from=$('savingsPeriodFrom').value, to=$('savingsPeriodTo').value;
  if(!from || !to)throw new Error('Vælg både fra- og til-dato.');
  if(from>to)throw new Error('Fra-dato skal være før eller samme dag som til-dato.');
  return new URLSearchParams({source,currency:$('currency').value,from,to}).toString();
}
function savingsDateLabel(value){
  return new Intl.DateTimeFormat('da-DK',{day:'numeric',month:'short',year:'numeric'}).format(new Date(value+'T12:00:00'));
}
function formatSavingsAmount(value){
  if(!/^[\d.]+(?:,\d{0,2})?$/.test(value))return value;
  const [whole, fraction]=value.replaceAll('.','').split(',');
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g,'.')+(fraction===undefined?'':','+fraction);
}
function attachSavingsMoneyInput(id){
  const input=$(id);
  input.addEventListener('input',event=>{
    const field=event.target, position=field.selectionStart;
    const count=field.value.slice(0,position).replaceAll('.','').length;
    field.value=formatSavingsAmount(field.value);
    let caret=0, seen=0;
    while(caret<field.value.length && seen<count){if(field.value[caret]!=='.')seen++;caret++;}
    field.setSelectionRange(caret,caret);
  });
  input.addEventListener('beforeinput',event=>{
    const field=event.target, start=field.selectionStart, end=field.selectionEnd;
    if(start!==end)return;
    if(event.inputType==='deleteContentBackward' && field.value[start-1]==='.')field.setSelectionRange(start-2,start);
    if(event.inputType==='deleteContentForward' && field.value[start]==='.')field.setSelectionRange(start,start+2);
  });
}
attachSavingsMoneyInput('savingsAmount');
attachSavingsMoneyInput('savingsSavedAmount');

function savingsStatus(goal){
  const a=goal.analysis;
  if(!(goal.analysis_account_ids || []).length && !['complete','expired','due_this_month'].includes(a.status))
    return ['neutral','Vælg konti til analysen','Rediger målet og sæt flueben ved de konti, der skal bruges til spareforslag.'];
  const amount=money(a.required_monthly,goal.currency,0);
  if(a.status==='complete')return ['complete','Målet er nået','Du har allerede sparet hele målbeløbet op.'];
  if(a.status==='expired')return ['danger','Deadline er passeret',`Der mangler ${money(a.remaining,goal.currency,0)} på målet.`];
  if(a.status==='due_this_month')return ['warning','Målet har deadline denne måned',`Der mangler ${money(a.remaining,goal.currency,2)}, som skal lægges til side inden månedens udgang. Der er ingen fremtidige opsparingsmåneder før deadline.`];
  if(a.status==='insufficient_data')return ['neutral','Mangler historik','FjordBudget skal bruge flere posteringer, før målet kan vurderes sikkert.'];
  if(a.status==='realistic')return ['good','Målet ser realistisk ud',`Du skal spare ca. ${amount} op om måneden. Dit historiske råderum er ca. ${money(a.average_available,goal.currency,0)}.`];
  if(a.status==='tight')return ['warning','Målet er stramt, men muligt',`Næsten hele dit gennemsnitlige råderum på ${money(a.average_available,goal.currency,0)} skal gå til målet.`];
  if(a.status==='possible_with_changes')return ['warning','Målet kræver ændringer',`Du mangler ca. ${money(a.monthly_shortfall,goal.currency,0)} om måneden. FjordBudget har fundet steder, hvor det muligvis kan hentes.`];
  return ['danger','Målet er ikke realistisk endnu',`Du mangler ca. ${money(a.monthly_shortfall,goal.currency,0)} om måneden, og de fundne besparelser dækker ikke hele forskellen.`];
}
function savingsSuggestion(item,currency,goal){
  const visits=new Intl.NumberFormat('da-DK',{maximumFractionDigits:1}).format(item.average_visits_per_month);
  const impact=item.goal_impact;
  const percent=impact?new Intl.NumberFormat('da-DK',{maximumFractionDigits:1}).format(impact.remaining_percent):'';
  const impactText=!impact?'':impact.extra_by_deadline>0?`<small class="suggestion-goal-impact">Det kan bringe dig <strong>${esc(money(impact.extra_by_deadline,currency,0))} tættere på ${esc(goal.name)}</strong> frem til udgangen af ${esc(monthName(goal.deadline))}${impact.remaining_percent>=.1?` — ${percent} % af det beløb, du mangler`:''}.${impact.months_sooner?` Med dette forslag alene peger estimatet mod ${esc(monthName(impact.projected_deadline))}, cirka ${impact.months_sooner} ${impact.months_sooner===1?'måned':'måneder'} tidligere.`:''}</small>`:'<small class="suggestion-goal-impact">Besparelsen går først til at dække dit negative månedlige råderum og giver endnu ikke ekstra opsparing til målet.</small>';
  return `<li><div class="goal-suggestion-copy"><strong>${esc(item.name)}</strong><span>${esc(item.purchases)} køb i historikken · ca. ${esc(visits)} køb/md. · ${esc(money(item.monthly_average,currency,0))}/md. i gennemsnit</span><small>Hvis du stopper med at handle her, kan du frigøre ca. <strong>${esc(money(item.recommended_cut,currency,0))}/md.</strong> ud fra dit ${item.saving_reference==='recent'?'seneste gennemsnit':'historiske gennemsnit'}.</small>${item.saving_reference==='recent'?`<small>Dit seneste gennemsnit er ${esc(money(item.recent_monthly_average,currency,0))}/md. Beregningen bruger det lavere niveau.</small>`:''}${impactText}</div><div class="goal-suggestion-actions"><b>Op til ${esc(money(item.recommended_cut,currency,0))}/md.</b><button type="button" class="text-button" data-skip-suggestion="${goal.id}" data-merchant="${esc(item.name)}" aria-label="Spring ${esc(item.name)} over" aria-haspopup="dialog" aria-controls="savingsSkipDialog">Spring over</button></div></li>`;
}
function savingsSkippedSuggestions(goal){
  const skipped=goal.analysis.skipped_suggestions || [];
  const permanent=goal.analysis.permanently_skipped_suggestions || [];
  const group=(items,duration,title,text)=>!items.length?'':`<details class="goal-skipped"><summary>${esc(title)} (${items.length})</summary><p>${esc(text)}</p><ul>${items.map(item=>`<li><span>${esc(item.name)}</span><button type="button" class="text-button" data-restore-suggestion="${goal.id}" data-duration="${duration}" data-merchant="${esc(item.name)}" aria-label="Tag ${esc(item.name)} med igen">Tag med igen</button></li>`).join('')}</ul></details>`;
  return group(skipped,'month','Sprunget over i '+monthName(goal.analysis.suggestion_month),'Disse forslag tæller ikke med i målets besparelser denne måned. De kan vises igen næste måned.')+
    group(permanent,'permanent','Sprunget over permanent','Disse forslag tæller ikke med i målets besparelser fremover. Du kan tage dem med igen her.');
}
function savingsSuggestions(goal){
  const suggestions=goal.analysis.suggestions || [];
  const h=goal.analysis.suggestion_history;
  const historyNote=h?.months_analyzed?`<p class="analysis-note suggestion-history">Spareforslag bygger på ${h.months_analyzed} måneders historik: <strong>${esc(savingsDateLabel(h.period_start))} – ${esc(savingsDateLabel(h.period_end))}</strong>. Sammenlignet med ${esc(savingsDateLabel(h.recent_period_start))} – ${esc(savingsDateLabel(h.recent_period_end))} for at tage højde for ændrede vaner.</p>`:'<p class="analysis-note suggestion-history">Spareforslag kræver historik fra afsluttede måneder. Der bruges op til 12 måneder, efterhånden som historikken bliver tilgængelig.</p>';
  if(!suggestions.length)return historyNote+(h?.months_analyzed?`<p class="analysis-note">${(goal.analysis.skipped_suggestions?.length || goal.analysis.permanently_skipped_suggestions?.length)?'Ingen flere relevante spareforslag efter dine fravalg.':'Ingen sikre forslag ud fra gentagne og fortsat aktuelle køb. Engangskøb regnes ikke som en fast månedlig besparelse.'}</p>`:'');
  const more=suggestions.slice(3);
  const rows=items=>items.map(item=>savingsSuggestion(item,goal.currency,goal)).join('');
  return `<div class="goal-suggestions"><h4>${goal.analysis.monthly_shortfall?'Forslag til at lukke forskellen':'Muligheder hvis du vil nå målet hurtigere'}</h4>${historyNote}<p class="muted">Scenarier for helt at stoppe køb. Beløbet kan kun spares, hvis det ikke bruges hos andre forhandlere.</p><p class="goal-suggestion-count">${suggestions.length===1?'Der er fundet 1 relevant forslag.':`Der er fundet ${suggestions.length} relevante forslag.`}</p><ul>${rows(suggestions.slice(0,3))}</ul>${more.length?`<details class="goal-more-suggestions"><summary><span class="suggestions-show-more">Vis ${more.length} flere forslag</span><span class="suggestions-show-less">Vis færre forslag</span></summary><ul>${rows(more)}</ul></details>`:''}${goal.analysis.projected_with_changes?`<p>Hvis du fastholder ${suggestions.length===1?'dette forslag':`alle ${suggestions.length} forslag`}, peger estimatet mod <strong>${esc(monthName(goal.analysis.projected_with_changes))}</strong>.</p>`:''}</div>`;
}
function renderSavingsProfile(profile){
  const merchants=profile.merchants.slice(0,5);
  const period=savingsDateLabel(profile.period_start)+' – '+savingsDateLabel(profile.period_end);
  $('savingsProfile').innerHTML=profile.months_analyzed?`
    <p class="savings-period-caption">Samlet overblik for <strong>${esc(period)}</strong> · målenes spareforslag bruger kun de konti, du vælger på hvert mål.</p>
    <div class="savings-profile-summary">
      <article><span>Indtægt i perioden</span><strong>${esc(money(profile.total_income,$('currency').value,0))}</strong></article>
      <article><span>Udgifter i perioden</span><strong>${esc(money(profile.total_expenses,$('currency').value,0))}</strong></article>
      <article><span>Råderum i perioden</span><strong class="${profile.total_available<0?'negative':''}">${esc(money(profile.total_available,$('currency').value,0))}</strong></article>
    </div>
    <div class="spending-breakdown">
      <div><h3>Forhandlere i perioden</h3>${merchants.length?`<ol>${merchants.map(item=>`<li><span>${esc(item.name)}<small>${item.purchases} køb${item.adjustable===false?' · fast udgift':''}</small></span><b>${esc(money(item.total,$('currency').value,0))}</b></li>`).join('')}</ol>`:'<p class="muted">Angiv forhandler på posteringer, så analysen kan blive mere konkret.</p>'}</div>
      <div><h3>Sådan findes besparelser</h3><p class="muted">Spareforslag viser, hvad du kan frigøre ved helt at stoppe køb hos en forhandler. Beløbet er det laveste af dit gennemsnit over op til 12 afsluttede måneder og de seneste tre måneder. Forhandlere uden nylige køb, engangskøb og faste udgifter udelades. Det forudsætter, at pengene ikke bruges hos andre forhandlere.</p></div>
    </div>
    <p class="analysis-note">Indtægt, udgifter og råderum bruger den valgte periode, omregnet til et månedligt niveau. Spareforslagene bruger separat op til 12 afsluttede måneders historik.</p>`:
    `<div class="empty-state"><h3>Ingen posteringer i perioden</h3><p>Der er ingen posteringer mellem ${esc(period)}. Vælg en anden periode for at analysere andre datoer.</p></div>`;
}
async function loadSavings(){
  const generation=++savingsGeneration;
  let scope;
  try{scope=savingsScope();}catch(error){showError('savingsError',error.message);return;}
  savingsLoadedScope='';savingsGoals=[];
  $('newHouseGoal').disabled=$('newSavingsGoal').disabled=true;
  $('savingsList').innerHTML='<p class="muted">Henter opsparingsmål …</p>';
  showError('savingsError','');
  try{
    const result=await api('/api/savings-goals?'+scope);
    if(generation!==savingsGeneration || scope!==savingsScope())return;
    savingsGoals=result.items;savingsAccounts=result.accounts || [];savingsLoadedScope=scope;
    renderSavingsProfile(result.profile);
    $('savingsList').innerHTML=savingsGoals.length?savingsGoals.map(goal=>{
      const deadline=new Intl.DateTimeFormat('da-DK',{month:'long',year:'numeric'}).format(new Date(goal.deadline+'-01T12:00:00'));
      const progress=goal.target_amount?Math.max(0,Math.min(100,goal.saved_amount/goal.target_amount*100)):0;
      const [tone,label,text]=savingsStatus(goal);
      const accountLine=goal.uses_live_balance
        ? `<p class="savings-account-source">${svg('bank')}<span>Følger <strong>${esc(goal.account_name)}</strong> live${goal.account_balance_available?'':' · saldo afventer'}</span></p>`
        : '';
      const chosenAccounts=(goal.analysis_account_ids || []).map(id=>savingsAccounts.find(account=>account.id===id)).filter(Boolean);
      const analysisSource=chosenAccounts.length
        ? '<p class="savings-analysis-source">'+svg('bank')+'<span>Spareforslag fra: <strong>'+chosenAccounts.map(account=>esc(account.name)).join(', ')+'</strong></span></p>'
        : '<p class="savings-analysis-source">Ingen konti valgt til spareforslag</p>';
      return `<article class="savings-card ${goal.featured?'featured':''}">
        <div class="savings-card-top"><span class="savings-icon">${svg('target')}</span>${goal.featured?'<span class="goal-featured">Vises på overblikket</span>':''}</div>
        <h3>${esc(goal.name)}</h3>
        <p class="savings-target">${esc(money(goal.saved_amount,goal.currency,2))} <small>af ${esc(money(goal.target_amount,goal.currency,2))}</small></p>
        ${accountLine}
        ${analysisSource}
        <div class="progress"><div class="progress-fill" style="width:${progress}%"></div></div>
        <p class="savings-deadline">Senest <time datetime="${esc(goal.deadline)}">${esc(deadline)}</time></p>
        <div class="goal-status ${tone}"><strong>${esc(label)}</strong><span>${esc(text)}</span></div>
        ${goal.analysis.months_analyzed && goal.analysis.months_remaining>0?`<div class="goal-numbers"><span>Kræver <b>${esc(money(goal.analysis.required_monthly,goal.currency,0))}/md.</b></span><span>Råderum <b>${esc(money(goal.analysis.average_available,goal.currency,0))}/md.</b></span></div>`:''}
        ${goal.analysis.remaining && goal.analysis.months_remaining>0?`<p class="analysis-note goal-timing">Beregnet fra ${esc(monthName(goal.analysis.first_saving_month))} til og med ${esc(deadline)} (${goal.analysis.months_remaining} ${goal.analysis.months_remaining===1?'måned':'måneder'}). Denne måneds opsparing regnes som en del af den nuværende saldo.</p>`:''}
        ${savingsSuggestions(goal)}
        ${savingsSkippedSuggestions(goal)}
        <div class="savings-actions"><button type="button" class="button quiet" data-edit-savings="${goal.id}" aria-label="Rediger ${esc(goal.name)}">Rediger</button><button type="button" class="text-button" data-delete-savings="${goal.id}" aria-label="Slet ${esc(goal.name)}">Slet</button></div>
      </article>`;
    }).join(''):'<div class="empty-state"><h3>Hvad drømmer du om?</h3><p>Opret dit første mål. FjordBudget beregner derefter, hvad det kræver pr. måned.</p></div>';
  }catch(error){if(generation===savingsGeneration){$('savingsList').innerHTML='';$('savingsProfile').innerHTML='';showError('savingsError',error.message);}}
  finally{if(generation===savingsGeneration)$('newHouseGoal').disabled=$('newSavingsGoal').disabled=false;}
}
function updateSavingsAccountMode(){
  const account=savingsAccounts.find(item=>item.id===$('savingsAccount').value);
  const linked=!!account;
  $('savingsManualAmountFields').hidden=linked;
  $('savingsAccountHint').hidden=!linked;
  if(linked){
    const accountLabel=account.last4?account.name+' · •• '+account.last4:account.name;
    const balance=account.balance===null?'Saldo afventer bankens næste opdatering':'Aktuel saldo: '+money(account.balance,account.currency,2);
    const hiddenNote=account.included?'':' · Kontoen er skjult fra det almindelige overblik';
    $('savingsAccountHint').textContent=accountLabel+' · '+balance+hiddenNote+'. Målet følger saldoen automatisk.';
  }
}
const purchaseFields=Array.from($('housePurchaseFields').querySelectorAll('input[name]'));
function purchaseValue(field){
  return field.value.replaceAll('.','').replace(',','.') || '0';
}
function displayPurchaseAmount(cents){
  return formatSavingsAmount((cents/100).toFixed(2).replace('.',','));
}
function updatePurchaseTotal(){
  for(const key of ['insurance_cost','advisor_cost']){
    const enabled=$(key+'Enabled').checked;
    $(key).hidden=$(key).disabled=$(key+'Label').hidden=!enabled;
  }
  const amounts=purchaseFields.map(field=>field.disabled?0:Math.round(Number(purchaseValue(field))*100));
  if(!amounts.every(Number.isSafeInteger)){
    for(const id of ['mortgageTotal','bankLoanTotal','deedTotal','mortgageFee','bankFee'])$(id).textContent='–';
    $('down_payment').placeholder='0';
    $('savingsAmount').value='';
    return;
  }
  const [price,enteredDeposit,insurance,advisor]=amounts.map(BigInt);
  const defaultDeposit=(price+10n)/20n;
  $('down_payment').placeholder=displayPurchaseAmount(Number(defaultDeposit));
  const deposit=$('down_payment').value ? enteredDeposit : defaultDeposit;
  const borrowed=price-deposit;
  const mortgageLimit=(price*80n+50n)/100n;
  const mortgage=borrowed<mortgageLimit ? borrowed : mortgageLimit;
  const currency=$('currency').value;
  $('mortgageTotal').textContent=borrowed<0n?'–':money(Number(mortgage),currency,2);
  $('bankLoanTotal').textContent=borrowed<0n?'–':money(Number(borrowed-mortgage),currency,2);
  const fee=BigInt($('housePurchaseFields').dataset.deedFee);
  const rate=BigInt($('housePurchaseFields').dataset.deedRate);
  const deed=fee+(price*rate+5000n)/10000n;
  $('deedTotal').textContent=money(Number(deed),$('currency').value,2);
  const registration=loan=>loan>0n ? 182500n+(loan+40n)/80n : 0n;
  const mortgageFee=registration(mortgage), bankFee=registration(borrowed-mortgage);
  $('mortgageFee').textContent=borrowed<0n?'–':money(Number(mortgageFee),currency,2);
  $('bankFee').textContent=borrowed<0n?'–':money(Number(bankFee),currency,2);
  $('savingsAmount').value=borrowed<0n?'':displayPurchaseAmount(Number(deposit+deed+mortgageFee+bankFee+insurance+advisor));
}
for(const field of purchaseFields)attachSavingsMoneyInput(field.id);
$('housePurchaseFields').addEventListener('input',updatePurchaseTotal);
function openSavings(goal=null,goalType=goal?.goal_type || 'standard'){
  $('savingsForm').reset();
  $('savingsForm').dataset.id=goal?.id || '';
  $('savingsForm').dataset.scope=savingsScope();
  $('savingsDialogTitle').textContent=goal?'Rediger opsparingsmål':'Nyt opsparingsmål';
  $('savingsForm').dataset.goalType=goalType;
  const house=goalType==='house';
  $('housePurchaseFields').disabled=$('housePurchaseFields').hidden=!house;
  $('savingsAmount').readOnly=house;
  document.querySelector('label[for="savingsAmount"]').textContent=house?'Opsparingsmål (udbetaling, tinglysning og tilvalg)':'Hvor meget vil du spare op?';
  if(house){
    $('savingsDialogTitle').textContent=goal?'Rediger huskøbsmål':'Tilføj mål til huskøb';
    $('savingsName').value='Opsparing til huskøb';
  }
  $('savingsContext').textContent=(source==='demo'?'Demodata':'Mine bankdata')+' · '+$('currency').value;
  $('savingsAccount').innerHTML='<option value="">Ingen konto – brug manuelt beløb</option>'+savingsAccounts.map(account=>{
    const suffix=account.last4?' · •• '+esc(account.last4):'';
    const hidden=account.included?'':' · skjult i overblik';
    return '<option value="'+esc(account.id)+'">'+esc(account.name)+suffix+hidden+'</option>';
  }).join('');
  const selected=new Set(goal?.analysis_account_ids || []);
  $('savingsAnalysisAccountChoices').innerHTML=savingsAccounts.length?savingsAccounts.map(account=>{
    const suffix=account.last4?' · •• '+esc(account.last4):'';
    const hidden=account.included?'':' · skjult i overblikket';
    return '<label class="checkbox-row savings-analysis-account"><input type="checkbox" name="analysis_account_ids" value="'+esc(account.id)+'"'+(selected.has(account.id)?' checked':'')+'><span>'+esc(account.name)+suffix+hidden+'</span></label>';
  }).join(''):'<p class="small muted">Der er ingen tilgængelige konti i denne datakilde og valuta. Du kan gemme målet og vælge konti senere.</p>';
  const currentYear=new Date().getFullYear();
  const yearSelect=$('deadlineYear');
  yearSelect.replaceChildren();
  for(let year=currentYear;year<=currentYear+10;year++){
    yearSelect.add(new Option(String(year),String(year)));
  }
  if(goal){
    $('savingsName').value=goal.name;
    $('savingsAmount').value=formatSavingsAmount((goal.target_amount/100).toFixed(2).replace('.',','));
    $('savingsSavedAmount').value=formatSavingsAmount(((goal.manual_saved_amount ?? goal.saved_amount)/100).toFixed(2).replace('.',','));
    $('savingsAccount').value=goal.account_id || '';
    const [year,month]=goal.deadline.split('-');
    if(Number(year)<currentYear || Number(year)>currentYear+10){
      const savedYear=new Option(year+' (gemt)',year);
      savedYear.disabled=true;
      yearSelect.add(savedYear);
    }
    yearSelect.value=year;
    $('deadlineMonth').value=month;
    $('savingsFeatured').checked=!!goal.featured;
  }
  if(house){
    const fee=goal?.deed_fee ?? 185000, rate=goal?.deed_rate ?? 60;
    Object.assign($('housePurchaseFields').dataset,{deedFee:fee,deedRate:rate});
    $('deedTerms').textContent='('+money(fee,$('currency').value,0)+' + '+(rate/100).toLocaleString('da-DK')+' % af husets pris)';
    for(const key of ['insurance_cost','advisor_cost'])$(key+'Enabled').checked=goal?.[key]!=null;
    for(const field of purchaseFields){
      const amount=goal?.[field.name];
      if(field.name==='down_payment' && goal?.house_price!=null && amount===Math.floor((goal.house_price+10)/20))continue;
      if(amount!=null)field.value=displayPurchaseAmount(amount);
    }
    updatePurchaseTotal();
  }
  updateSavingsAccountMode();
  showError('savingsFormError','');$('savingsDialog').showModal();$(house?'house_price':'savingsName').focus();
}
$('savingsPeriodForm').addEventListener('submit',async event=>{
  event.preventDefault();
  await loadSavings();
});
$('savingsAccount').addEventListener('change',updateSavingsAccountMode);

window.renderFeaturedGoal=function(goal){
  const panel=$('featuredGoalPanel');
  if(!goal){panel.hidden=true;panel.innerHTML='';return;}
  panel.hidden=false;
  const a=goal.analysis, progress=goal.target_amount?Math.max(0,Math.min(100,goal.saved_amount/goal.target_amount*100)):0;
  const [tone,label,text]=savingsStatus(goal);
  const liveAccount=goal.uses_live_balance?`<small class="featured-goal-account">${svg('bank')} Følger ${esc(goal.account_name)} live</small>`:'';
  panel.innerHTML=`<div class="featured-goal-copy"><p class="eyebrow">DIT AKTIVE MÅL</p><h2>${esc(goal.name)}</h2><p>${esc(text)}</p><button type="button" class="text-button" data-view="savings">Se analyse og forslag <span>→</span></button></div>
    <div class="featured-goal-numbers"><span>${esc(money(goal.saved_amount,goal.currency,0))} af ${esc(money(goal.target_amount,goal.currency,0))}</span>${liveAccount}<div class="progress"><div class="progress-fill" style="width:${progress}%"></div></div><strong class="${tone}">${esc(label)}</strong>${a.months_analyzed && a.months_remaining>0?`<small>${esc(money(a.required_monthly,goal.currency,0))}/md. nødvendigt fra ${esc(monthName(a.first_saving_month))} · ${esc(money(a.average_available,goal.currency,0))}/md. historisk råderum</small>`:''}</div>`;
};
$('newHouseGoal').addEventListener('click',()=>openSavings(null,'house'));
$('newSavingsGoal').addEventListener('click',()=>openSavings());
$('savingsList').addEventListener('click',async event=>{
  const button=event.target.closest('[data-edit-savings],[data-delete-savings],[data-skip-suggestion],[data-restore-suggestion]');if(!button || savingsLoadedScope!==savingsScope())return;
  const goal=savingsGoals.find(g=>g.id===Number(button.dataset.editSavings || button.dataset.deleteSavings || button.dataset.skipSuggestion || button.dataset.restoreSuggestion));if(!goal)return;
  if(button.hasAttribute('data-skip-suggestion')){
    const form=$('savingsSkipForm');
    if(form.dataset.busy==='true')return;
    Object.assign(form.dataset,{id:String(goal.id),merchant:button.dataset.merchant,month:goal.analysis.suggestion_month,scope:savingsLoadedScope});
    $('savingsSkipText').textContent=`Hvor længe vil du udelade forslaget fra ${button.dataset.merchant} i målet “${goal.name}”?`;
    showError('savingsSkipError','');$('savingsSkipDialog').showModal();
    form.querySelector('[value="month"]').focus();return;
  }
  if(button.hasAttribute('data-restore-suggestion')){
    const scope=savingsLoadedScope;
    button.disabled=true;showError('savingsError','');
    try{
      await api('/api/savings-goals/'+goal.id+'/suggestion-skips?'+scope,{method:'DELETE',body:JSON.stringify({merchant:button.dataset.merchant,month:goal.analysis.suggestion_month,duration:button.dataset.duration || 'month'})});
      if(scope!==savingsScope())return;
      toast('Forslaget er taget med igen');
      await refresh();
    }catch(error){if(scope===savingsScope())showError('savingsError',error.message);}
    finally{button.disabled=false;}
    return;
  }
  if(button.hasAttribute('data-edit-savings')){openSavings(goal);return;}
  $('savingsDeleteForm').dataset.id=goal.id;$('savingsDeleteForm').dataset.scope=savingsScope();
  $('savingsDeleteText').textContent=`Vil du slette opsparingsmålet “${goal.name}”? Dine konti og posteringer bevares.`;
  showError('savingsDeleteError','');$('savingsDeleteDialog').showModal();
});
$('savingsForm').addEventListener('submit',async event=>{
  event.preventDefault();const button=event.submitter, form=event.currentTarget;button.disabled=true;showError('savingsFormError','');
  try{
    const values=Object.fromEntries(new FormData(form));
    values.deadline=$('deadlineYear').value.padStart(4,'0')+'-'+$('deadlineMonth').value;
    values.goal_type=form.dataset.goalType;
    if(values.goal_type==='house'){
      for(const field of purchaseFields)values[field.name]=field.disabled?null:purchaseValue(field);
      if(!$('down_payment').value)delete values.down_payment;
    }
    values.target_amount=values.target_amount.replaceAll('.','').replace(',','.');
    values.saved_amount=(values.saved_amount || '0').replaceAll('.','').replace(',','.');
    values.account_id=values.account_id || null;
    values.analysis_account_ids=Array.from(form.querySelectorAll('input[name="analysis_account_ids"]:checked'),input=>input.value);
    values.featured=$('savingsFeatured').checked;
    await api('/api/savings-goals'+(form.dataset.id?'/'+form.dataset.id:'')+'?'+form.dataset.scope,{method:form.dataset.id?'PUT':'POST',body:JSON.stringify(values)});
    $('savingsDialog').close();toast('Opsparingsmålet er gemt');await refresh();if(view==='savings')await loadSavings();
  }catch(error){showError('savingsFormError',error.message);}finally{button.disabled=false;}
});
$('savingsDeleteForm').addEventListener('submit',async event=>{
  event.preventDefault();const button=event.submitter, form=event.currentTarget;button.disabled=true;showError('savingsDeleteError','');
  try{await api('/api/savings-goals/'+form.dataset.id+'?'+form.dataset.scope,{method:'DELETE'});$('savingsDeleteDialog').close();toast('Opsparingsmålet er slettet');await refresh();if(view==='savings')await loadSavings();}
  catch(error){showError('savingsDeleteError',error.message);}finally{button.disabled=false;}
});

$('savingsSkipDialog').addEventListener('cancel',event=>{
  if($('savingsSkipForm').dataset.busy==='true')event.preventDefault();
});
$('savingsSkipForm').addEventListener('submit',async event=>{
  event.preventDefault();const form=event.currentTarget;
  if(form.dataset.busy==='true')return;
  const {id,merchant,month,scope}=form.dataset, duration=event.submitter?.value || 'month';
  const dialog=$('savingsSkipDialog'), buttons=dialog.querySelectorAll('button');
  form.dataset.busy='true';buttons.forEach(button=>button.disabled=true);showError('savingsSkipError','');
  try{
    if(scope!==savingsScope())throw new Error('Visningen er ændret. Luk vinduet og åbn forslaget igen.');
    await api('/api/savings-goals/'+id+'/suggestion-skips?'+scope,{method:'PUT',body:JSON.stringify({merchant,month,duration})});
    dialog.close();
    if(scope!==savingsScope())return;
    toast(duration==='permanent'?'Forslaget er sprunget over permanent':'Forslaget er sprunget over denne måned');
    await refresh();
    if(scope===savingsScope() && view==='savings'){
      const next=document.querySelector(`[data-skip-suggestion="${id}"]`) || document.querySelector(`[data-edit-savings="${id}"]`);
      next?.focus({preventScroll:true});
    }
  }catch(error){showError('savingsSkipError',error.message);}
  finally{form.dataset.busy='false';buttons.forEach(button=>button.disabled=false);}
});
