import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Activity, Bell, Check, CheckCircle2, ChevronDown, CircleHelp, Clock3, HeartHandshake, Languages, Mic, MicOff, Pill, Plus, ShieldCheck, Sparkles, Volume2, X } from 'lucide-react';

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const copy = {
  en: { hello:'Good morning', subtitle:'Your health routine, made simpler.', today:'Today’s overview', medicines:'My medicines', doses:'Dose tracker', caregiver:'Caregiver view', add:'Add medicine', speak:'Speak your prescription', listening:'Listening… speak now', type:'Or type the instructions here', placeholder:'Example: I take [medicine name], [strength], [amount], [frequency]…', process:'Understand instructions', schedule:'Today’s schedule', taken:'Taken', missed:'Missed', upcoming:'Upcoming', confirm:'Confirm details', cancel:'Cancel', save:'Save confirmed medicine', safety:'DawaiSaathi organises instructions you provide. It does not prescribe, diagnose, or change doses.', empty:'No medicines added yet', emptyHint:'Add instructions using your voice or by typing them.', patient:'Patient', caregiverTitle:'Caregiver summary', history:'Recent dose activity', noHistory:'No dose activity yet.', language:'Language', demo:'Demo mode', api:'Gemini connected', review:'Review every detail against the original prescription before confirming.', missing:'Please clarify missing or uncertain details with your doctor or pharmacist. Do not guess.' },
  ta: { hello:'காலை வணக்கம்', subtitle:'உங்கள் மருந்து வழக்கத்தை எளிதாக்குங்கள்.', today:'இன்றைய நிலவரம்', medicines:'எனது மருந்துகள்', doses:'மருந்து பதிவு', caregiver:'பராமரிப்பாளர் பார்வை', add:'மருந்தைச் சேர்', speak:'மருந்துச் சீட்டு விவரங்களைப் பேசுங்கள்', listening:'கேட்கிறது… பேசுங்கள்', type:'அல்லது விவரங்களை இங்கே தட்டச்சு செய்யுங்கள்', placeholder:'உதாரணம்: மருந்தின் பெயர், அளவு, எத்தனை முறை…', process:'விவரங்களைப் புரிந்துகொள்', schedule:'இன்றைய அட்டவணை', taken:'எடுத்துவிட்டேன்', missed:'தவறிவிட்டது', upcoming:'வரவிருப்பவை', confirm:'விவரங்களை உறுதிப்படுத்து', cancel:'ரத்து செய்', save:'உறுதிப்படுத்திய மருந்தைச் சேமி', safety:'நீங்கள் வழங்கும் விவரங்களை DawaiSaathi ஒழுங்குபடுத்தும். இது மருந்து பரிந்துரை அல்லது நோயறிதல் செய்யாது.', empty:'இன்னும் மருந்துகள் சேர்க்கப்படவில்லை', emptyHint:'குரல் அல்லது தட்டச்சு மூலம் விவரங்களைச் சேர்க்கவும்.', patient:'பயனர்', caregiverTitle:'பராமரிப்பாளர் சுருக்கம்', history:'சமீபத்திய மருந்துப் பதிவு', noHistory:'மருந்துப் பதிவு எதுவும் இல்லை.', language:'மொழி', demo:'டெமோ முறை', api:'Gemini இணைக்கப்பட்டது', review:'உறுதிப்படுத்தும் முன் அசல் மருந்துச் சீட்டுடன் ஒவ்வொரு விவரத்தையும் சரிபார்க்கவும்.', missing:'தெளிவில்லாத விவரங்களுக்கு மருத்துவர் அல்லது மருந்தாளரிடம் கேளுங்கள். ஊகிக்க வேண்டாம்.' },
  hi: { hello:'सुप्रभात', subtitle:'दवाइयों की दिनचर्या अब आसान।', today:'आज का सारांश', medicines:'मेरी दवाइयाँ', doses:'खुराक ट्रैकर', caregiver:'देखभालकर्ता दृश्य', add:'दवा जोड़ें', speak:'दवा के निर्देश बोलें', listening:'सुन रहे हैं… बोलिए', type:'या निर्देश यहाँ लिखें', placeholder:'उदाहरण: दवा का नाम, मात्रा, कितनी बार…', process:'निर्देश समझें', schedule:'आज का शेड्यूल', taken:'ले ली', missed:'छूट गई', upcoming:'आने वाली', confirm:'विवरण की पुष्टि करें', cancel:'रद्द करें', save:'पुष्ट दवा सहेजें', safety:'DawaiSaathi आपके दिए निर्देशों को व्यवस्थित करता है। यह दवा निर्धारित या निदान नहीं करता।', empty:'अभी कोई दवा नहीं जोड़ी गई', emptyHint:'आवाज़ या टाइप करके निर्देश जोड़ें।', patient:'मरीज़', caregiverTitle:'देखभालकर्ता सारांश', history:'हाल की खुराक गतिविधि', noHistory:'अभी कोई गतिविधि नहीं।', language:'भाषा', demo:'डेमो मोड', api:'Gemini जुड़ा है', review:'पुष्टि से पहले मूल पर्चे से हर विवरण जाँचें।', missing:'अस्पष्ट जानकारी के लिए डॉक्टर या फार्मासिस्ट से पूछें। अनुमान न लगाएँ।' }
};
const langTag = {en:'en-IN',ta:'ta-IN',hi:'hi-IN'};
const read = (key, lang) => copy[lang]?.[key] || copy.en[key];

function App(){
  const [lang,setLang]=useState(localStorage.getItem('ds_lang')||'en');
  const [page,setPage]=useState('patient');
  const [text,setText]=useState('');
  const [listening,setListening]=useState(false);
  const [busy,setBusy]=useState(false);
  const [draft,setDraft]=useState(null);
  const [error,setError]=useState('');
  const [medicines,setMedicines]=useState(()=>JSON.parse(localStorage.getItem('ds_medicines')||'[]'));
  const [activity,setActivity]=useState(()=>JSON.parse(localStorage.getItem('ds_activity')||'[]'));
  const [apiMode,setApiMode]=useState('demo');
  const [reminders,setReminders]=useState([]);
  const [callHistory,setCallHistory]=useState([]);
  const [patientName,setPatientName]=useState('');
  const [patientPhone,setPatientPhone]=useState('');
  const [reminderMedicine,setReminderMedicine]=useState('');
  const [reminderTime,setReminderTime]=useState('08:00');
  const [callConsent,setCallConsent]=useState(false);
  const [callMessage,setCallMessage]=useState('');
  const [callBusy,setCallBusy]=useState(false);
  const [calleConfigured,setCalleConfigured]=useState(false);
  const recognition=useRef(null);
  const t=(k)=>read(k,lang);
  useEffect(()=>{localStorage.setItem('ds_lang',lang)},[lang]);
  useEffect(()=>{localStorage.setItem('ds_medicines',JSON.stringify(medicines))},[medicines]);
  useEffect(()=>{localStorage.setItem('ds_activity',JSON.stringify(activity))},[activity]);
  useEffect(()=>{fetch(`${API}/api/reminders`).then(r=>r.ok?r.json():[]).then(setReminders).catch(()=>{});fetch(`${API}/api/calls`).then(r=>r.ok?r.json():[]).then(setCallHistory).catch(()=>{});fetch(`${API}/api/health`).then(r=>r.json()).then(d=>setCalleConfigured(!!d.calle_configured)).catch(()=>{});},[]);
  useEffect(()=>{if(!reminderMedicine&&medicines.length)setReminderMedicine(medicines[0].id)},[medicines,reminderMedicine]);
  const createReminder=async()=>{
    const med=medicines.find(m=>m.id===reminderMedicine);
    if(!med||!patientName.trim()||!patientPhone.trim()||!callConsent){setCallMessage('Enter patient details, choose a confirmed medicine, and record patient consent.');return;}
    setCallBusy(true);setCallMessage('');
    try{const res=await fetch(`${API}/api/reminders`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({patient_name:patientName.trim(),phone:patientPhone.trim(),medicine_name:med.medicine_name,instruction:[med.frequency,med.timing].filter(Boolean).join(', ')||'as recorded in the confirmed prescription',reminder_time:reminderTime,language:lang,consent:true})});const data=await res.json();if(!res.ok)throw new Error(data.detail||'Could not create reminder');setReminders(await (await fetch(`${API}/api/reminders`)).json());setCallMessage(`Daily CALL-E reminder scheduled for ${data.reminder_time} (${data.timezone}). ${data.calle_configured?'CALL-E API is connected.':'Add CALLE_API_KEY to backend/.env to enable real calls.'}`);setCallConsent(false);}catch(e){setCallMessage(e.message)}finally{setCallBusy(false)}
  };
  const callReminderNow=async(id)=>{setCallBusy(true);setCallMessage('Submitting call to CALL-E…');try{const res=await fetch(`${API}/api/reminders/${id}/call`,{method:'POST'});const data=await res.json();if(!res.ok)throw new Error(data.detail||'Call could not be started');setCallMessage(`CALL-E call status: ${data.status||'submitted'}.`);setReminders(await (await fetch(`${API}/api/reminders`)).json());}catch(e){setCallMessage(e.message)}finally{setCallBusy(false)}};
  const cancelReminder=async(id)=>{try{const res=await fetch(`${API}/api/reminders/${id}`,{method:'DELETE'});if(!res.ok)throw new Error('Could not cancel reminder');setReminders(await (await fetch(`${API}/api/reminders`)).json())}catch(e){setCallMessage(e.message)}};

  const startVoice=()=>{
    setError('');
    const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
    if(!SR){setError('Speech recognition is unavailable in this browser. Please type the instructions instead.');return;}
    const rec=new SR(); rec.lang=langTag[lang]; rec.interimResults=false; rec.maxAlternatives=1;
    rec.onstart=()=>setListening(true);
    rec.onend=()=>setListening(false);
    rec.onerror=()=>{setListening(false);setError('Voice input failed. Please try again or type the instructions.');};
    rec.onresult=(e)=>setText(e.results[0][0].transcript);
    recognition.current=rec; rec.start();
  };
  const stopVoice=()=>{recognition.current?.stop();setListening(false)};
  const speak=(value)=>{
    if(!('speechSynthesis' in window)){setError('Voice playback is not supported here.');return;}
    window.speechSynthesis.cancel();
    const u=new SpeechSynthesisUtterance(value);u.lang=langTag[lang];window.speechSynthesis.speak(u);
  };
  const extract=async()=>{
    if(!text.trim()){setError('Please speak or type medicine instructions first.');return;}
    setBusy(true);setError('');setDraft(null);
    try{
      const res=await fetch(`${API}/api/extract`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({transcript:text,language:lang})});
      if(!res.ok) throw new Error('API unavailable');
      const data=await res.json();setDraft(data);setApiMode(data.mode||'gemini');
    }catch{
      setApiMode('demo');
      const low=text.toLowerCase();
      const name=(text.match(/(?:take|taking|tablet of|medicine)\s+([A-Za-z][A-Za-z0-9-]*)/i)||[])[1]||'Please verify medicine name';
      setDraft({medicine_name:name,strength:null,quantity_per_dose:null,frequency:null,timing:null,duration:null,missing_fields:['strength','quantity_per_dose','frequency','timing'],requires_confirmation:true,mode:'demo'});
      setError('Backend unavailable. Demo extraction is shown for interface testing only. Please verify and fill every field manually.');
    }finally{setBusy(false);}
  };
  const updateDraft=(key,value)=>setDraft(d=>({...d,[key]:value,missing_fields:(d.missing_fields||[]).filter(x=>x!==key)}));
  const saveDraft=()=>{
    if(!draft)return;
    const required=['medicine_name','strength','quantity_per_dose','frequency','timing'];
    const missing=required.filter(k=>!String(draft[k]||'').trim());
    if(missing.length){setDraft(d=>({...d,missing_fields:missing}));setError('Complete or clarify all required fields before saving.');return;}
    const item={...draft,id:crypto.randomUUID(),confirmed:true,createdAt:new Date().toISOString()};
    setMedicines(m=>[...m,item]);setDraft(null);setText('');setPage('patient');
  };
  const logDose=(med,status)=>{
    const row={id:crypto.randomUUID(),medicine:med.medicine_name,status,time:new Date().toISOString()};
    setActivity(a=>[row,...a].slice(0,30));
  };
  const remove=(id)=>setMedicines(m=>m.filter(x=>x.id!==id));
  const taken=activity.filter(x=>x.status==='taken').length;
  const fields=[['medicine_name','Medicine name'],['strength','Strength'],['quantity_per_dose','Amount per dose'],['frequency','Frequency'],['timing','Timing / food instructions'],['duration','Duration (optional)']];
  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><HeartHandshake size={22}/></div><div><b>DawaiSaathi</b><small>Speak. Confirm. Remember.</small></div></div>
      <div className="side-label">WORKSPACE</div>
      <button className={page==='patient'?'nav active':'nav'} onClick={()=>setPage('patient')}><Pill size={18}/>{t('patient')}</button>
      <button className={page==='caregiver'?'nav active':'nav'} onClick={()=>setPage('caregiver')}><HeartHandshake size={18}/>{t('caregiver')}</button>
      <div className="side-bottom"><div className="privacy"><ShieldCheck size={17}/><span><b>Private by design</b><small>Medicine notes stay local; call details use the backend.</small></span></div><small className="version">DAWAISAATHI · CALL-E OUTBOUND</small></div>
    </aside>
    <main className="main">
      <header className="topbar"><div className="mobile-brand"><HeartHandshake/> DawaiSaathi</div><div className="top-actions"><span className="status"><span className="dot"/>{apiMode==='gemini'?t('api'):t('demo')}</span><label className="language"><Languages size={16}/><span>{t('language')}</span><select value={lang} onChange={e=>setLang(e.target.value)}><option value="en">English</option><option value="ta">தமிழ்</option><option value="hi">हिन्दी</option></select><ChevronDown size={14}/></label><div className="avatar">DS</div></div></header>
      {page==='patient'?<section className="content">
        <div className="welcome"><div><div className="eyebrow">DAWAISAATHI · YOUR DAILY COMPANION</div><h1>{t('hello')} <span>👋</span></h1><p>{t('subtitle')}</p></div><div className="date-chip"><Clock3 size={16}/>{new Date().toLocaleDateString(langTag[lang],{weekday:'short',day:'numeric',month:'short'})}</div></div>
        <div className="stats"><div className="stat-card"><div className="stat-icon lavender"><Pill/></div><div><small>CONFIRMED MEDICINES</small><strong>{medicines.length}</strong><span>Saved on this device</span></div></div><div className="stat-card"><div className="stat-icon mint"><CheckCircle2/></div><div><small>DOSES LOGGED</small><strong>{activity.length}</strong><span>{taken} marked as taken</span></div></div><div className="stat-card"><div className="stat-icon peach"><Bell/></div><div><small>REMINDER STATUS</small><strong>{medicines.length?'Ready':'Not set'}</strong><span>In-app schedule view</span></div></div></div>
        <div className="section-heading schedule-heading"><div><h2>CALL-E patient reminder calls</h2><p>Schedule a daily outgoing phone reminder for a confirmed medicine.</p></div><span className="ai-pill">CALL-E · OUTBOUND</span></div>
        <div className="entry-card call-panel">
          <div className="field-grid">
            <label className="field"><span>Patient name</span><input value={patientName} onChange={e=>setPatientName(e.target.value)} placeholder="Patient's name" /></label>
            <label className="field"><span>Patient phone (international format)</span><input value={patientPhone} onChange={e=>setPatientPhone(e.target.value)} placeholder="+919876543210" /></label>
            <label className="field"><span>Confirmed medicine</span><select value={reminderMedicine} onChange={e=>setReminderMedicine(e.target.value)}><option value="">Select a saved medicine</option>{medicines.map(m=><option key={m.id} value={m.id}>{m.medicine_name}</option>)}</select></label>
            <label className="field"><span>Daily call time (India time)</span><input type="time" value={reminderTime} onChange={e=>setReminderTime(e.target.value)} /></label>
          </div>
          <label className="consent-line"><input type="checkbox" checked={callConsent} onChange={e=>setCallConsent(e.target.checked)} /> I confirm the patient has agreed to receive automated AI reminder calls at this number.</label>
          <button className="primary" onClick={createReminder} disabled={callBusy||!medicines.length||!callConsent}>{callBusy?'Please wait…':'Schedule daily phone reminder'} <Bell size={16}/></button>
          <p className="call-disclaimer">Calls identify themselves as AI and only repeat the patient's confirmed schedule. They do not prescribe or change doses. The backend must remain running for scheduled calls.</p>
          {callMessage&&<div className="alert"><CircleHelp size={17}/>{callMessage}</div>}
          <div className="call-notice"><b>{calleConfigured?'CALL-E API connected':'CALL-E API not configured'}</b><span>{calleConfigured?'API credentials detected.':'Add CALLE_API_KEY to backend/.env to place real calls.'} New CALL-E accounts receive 100 free credits; usage beyond that is charged. India calling is listed for development/testing, not assured production availability.</span></div>
        </div>
        <div className="section-heading"><div><h2>Scheduled phone reminders</h2><p>Daily outgoing calls managed by the backend.</p></div><span className="count">{reminders.filter(r=>r.active).length} active</span></div>
        {reminders.length?<div className="medicine-list">{reminders.map(r=><article className="medicine-card call-reminder" key={r.id}><div className="medicine-symbol"><Bell/></div><div className="medicine-info"><b>{r.patient_name} · {r.medicine_name}</b><span>{r.phone} · {r.reminder_time} daily ({r.language.toUpperCase()})</span><small>Status: {r.last_status||'scheduled'}{r.last_call_id?` · Call ID ${r.last_call_id}`:''}</small></div><span className="confirmed">{r.active?'Active':'Paused'}</span><div className="dose-actions"><button onClick={()=>callReminderNow(r.id)} disabled={callBusy||!r.active}>Call now</button><button onClick={()=>cancelReminder(r.id)} disabled={!r.active}>Cancel</button></div></article>)}</div>:<div className="empty"><Bell/><b>No phone reminders scheduled</b><p>Save a confirmed medicine and add a patient phone number to schedule an outgoing call.</p></div>}
        <div className="section-heading schedule-heading"><div><h2>Recent CALL-E call attempts</h2><p>Submission status recorded by DawaiSaathi.</p></div><span className="count">{callHistory.length} calls</span></div>
        <div className="history-card">{callHistory.length?callHistory.slice(0,8).map(c=><div className="history-row" key={c.id}><div className="history-check"><Bell size={15}/></div><div><b>{c.patient_name||'Patient'} · {c.medicine_name||'Medicine reminder'}</b><small>{new Date(c.created_at).toLocaleString(langTag[lang])}</small></div><span className="tag-taken">{c.status}</span></div>):<p className="muted">No CALL-E calls have been submitted yet.</p>}</div>
        <div className="section-heading"><div><h2>{t('add')}</h2><p>Enter only what your prescription or healthcare professional says.</p></div><span className="ai-pill"><Sparkles size={14}/> GEMINI ASSISTED</span></div>
        <div className="entry-card">
          <div className="entry-top"><div className="mic-orb"><Mic size={25}/></div><div><h3>{t('speak')}</h3><p>Use your preferred language. You can review everything before saving.</p></div></div>
          <button className={listening?'voice-button listening':'voice-button'} onClick={listening?stopVoice:startVoice}>{listening?<MicOff size={19}/>:<Mic size={19}/>} {listening?t('listening'):'Tap to speak'}</button>
          <div className="or"><span>OR</span></div><label className="input-label">{t('type')}</label><textarea value={text} onChange={e=>setText(e.target.value)} placeholder={t('placeholder')} rows="3"/>
          <div className="entry-footer"><span><ShieldCheck size={15}/> No medicine is saved without your confirmation.</span><button className="primary" disabled={busy||!text.trim()} onClick={extract}>{busy?'Processing…':t('process')} <Sparkles size={16}/></button></div>
          {error&&<div className="alert"><CircleHelp size={17}/>{error}</div>}
        </div>
        {draft&&<div className="review-card"><div className="review-head"><div><span className="eyebrow">REVIEW BEFORE SAVING</span><h3>{t('confirm')}</h3></div><button className="icon-button" onClick={()=>setDraft(null)}><X/></button></div><p className="review-note">{t('review')}</p><div className="field-grid">{fields.map(([key,label])=><label className="field" key={key}><span>{label}{key==='duration'?'':' *'}</span><input value={draft[key]||''} onChange={e=>updateDraft(key,e.target.value)} placeholder="Not provided"/></label>)}</div>{(draft.missing_fields||[]).length>0&&<div className="alert warning"><CircleHelp size={17}/>{t('missing')} Missing: {draft.missing_fields.join(', ')}</div>}<div className="review-actions"><button className="secondary" onClick={()=>setDraft(null)}>{t('cancel')}</button><button className="primary" onClick={saveDraft}><Check size={17}/>{t('save')}</button></div></div>}
        <div className="section-heading schedule-heading"><div><h2>{t('schedule')}</h2><p>{t('medicines')}</p></div><span className="count">{medicines.length} {medicines.length===1?'medicine':'medicines'}</span></div>
        {medicines.length===0?<div className="empty"><div className="empty-icon"><Pill size={25}/></div><b>{t('empty')}</b><p>{t('emptyHint')}</p></div>:<div className="medicine-list">{medicines.map(m=><article className="medicine-card" key={m.id}><div className="medicine-symbol"><Pill/></div><div className="medicine-info"><b>{m.medicine_name}</b><span>{m.strength} · {m.quantity_per_dose}</span><small>{m.frequency} · {m.timing}</small></div><span className="confirmed"><CheckCircle2 size={14}/> Confirmed</span><button className="icon-button delete" title="Remove" onClick={()=>remove(m.id)}><X size={17}/></button><div className="dose-actions"><button onClick={()=>logDose(m,'taken')}><Check size={15}/>{t('taken')}</button><button onClick={()=>logDose(m,'missed')}><X size={15}/>{t('missed')}</button></div></article>)}</div>}
        <div className="safety-strip"><ShieldCheck size={19}/><span>{t('safety')}</span></div>
      </section>:<section className="content">
        <div className="welcome"><div><div className="eyebrow">DAWAISAATHI · SHARED CARE</div><h1>{t('caregiverTitle')}</h1><p>Review the confirmed plan and recent activity on this device.</p></div></div>
        <div className="stats"><div className="stat-card"><div className="stat-icon lavender"><Pill/></div><div><small>CONFIRMED MEDICINES</small><strong>{medicines.length}</strong><span>Current list</span></div></div><div className="stat-card"><div className="stat-icon mint"><CheckCircle2/></div><div><small>DOSES MARKED TAKEN</small><strong>{taken}</strong><span>From user check-ins</span></div></div><div className="stat-card"><div className="stat-icon peach"><Activity/></div><div><small>ACTIVITY ENTRIES</small><strong>{activity.length}</strong><span>Recent records</span></div></div></div>
        <div className="section-heading"><div><h2>{t('medicines')}</h2><p>Only entries explicitly confirmed by the user appear here.</p></div></div>
        {medicines.length? <div className="medicine-list">{medicines.map(m=><article className="medicine-card" key={m.id}><div className="medicine-symbol"><Pill/></div><div className="medicine-info"><b>{m.medicine_name}</b><span>{m.strength} · {m.quantity_per_dose}</span><small>{m.frequency} · {m.timing}</small></div><span className="confirmed"><CheckCircle2 size={14}/> Confirmed</span></article>)}</div>:<div className="empty"><Pill/><b>{t('empty')}</b></div>}
        <div className="section-heading schedule-heading"><div><h2>{t('history')}</h2><p>Based on user-reported dose actions.</p></div></div>
        <div className="history-card">{activity.length?activity.map(a=><div className="history-row" key={a.id}><div className={a.status==='taken'?'history-check':'history-missed'}>{a.status==='taken'?<Check size={16}/>:<X size={16}/>}</div><div><b>{a.medicine}</b><small>{new Date(a.time).toLocaleString(langTag[lang])}</small></div><span className={a.status==='taken'?'tag-taken':'tag-missed'}>{a.status}</span></div>):<p className="muted">{t('noHistory')}</p>}</div>
        <div className="safety-strip"><ShieldCheck size={19}/><span>This is a user-reported activity log, not proof that a medicine was taken.</span></div>
      </section>}
      <footer className="footer">DawaiSaathi is a prototype for organising user-provided instructions. Always follow the original prescription and consult a qualified healthcare professional when uncertain.</footer>
    </main>
  </div>
}
export default App;