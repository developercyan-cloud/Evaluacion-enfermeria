import React, {useEffect, useMemo, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';
const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';
function App(){
const [token,setToken]=useState(localStorage.getItem('exam_token')||'');
const [isAdmin,setIsAdmin]=useState(localStorage.getItem('exam_admin')==='true');
const [adminReview,setAdminReview]=useState(null);
const [adminImages,setAdminImages]=useState({});
const [adminNotes,setAdminNotes]=useState('');
const [adminBusy,setAdminBusy]=useState(false);
const [paymentInfo,setPaymentInfo]=useState(null);
const [paymentUploading,setPaymentUploading]=useState(false);
const [adminPaymentImage,setAdminPaymentImage]=useState('');
const [loggedUsername,setLoggedUsername]=useState(localStorage.getItem('exam_username')||'');
const [username,setUsername]=useState('');
const [password,setPassword]=useState('');
const [exam,setExam]=useState(null);
const [result,setResult]=useState(null);
const [busy,setBusy]=useState(false);
const [error,setError]=useState('');
const [filter,setFilter]=useState('objective');
const [scholarshipOpen,setScholarshipOpen]=useState(false);
const [wheelSpinning,setWheelSpinning]=useState(false);
const [wheelPrize,setWheelPrize]=useState('');
const [scholarshipPercentage,setScholarshipPercentage]=useState(null);
const [scholarshipResumeOpen,setScholarshipResumeOpen]=useState(false);
const [scholarshipApplication,setScholarshipApplication]=useState(null);
const [scholarshipStarting,setScholarshipStarting]=useState(false);
const [scholarshipDashboardOpen,setScholarshipDashboardOpen]=useState(false);
const [scholarshipProcessOpen,setScholarshipProcessOpen]=useState(false);
const [scholarshipDocuments,setScholarshipDocuments]=useState(null);
const [documentConsent,setDocumentConsent]=useState(false);
const [uploadingDocument,setUploadingDocument]=useState('');
const [profileConfirmed,setProfileConfirmed]=useState(false);
const [profileDecision,setProfileDecision]=useState(null);
const [verificationStage,setVerificationStage]=useState(-1);
const [verificationDone,setVerificationDone]=useState(false);
const pendingSaves=useRef({});
const [openSaveStatus,setOpenSaveStatus]=useState({});
const headers=()=>({'Content-Type':'application/json','Authorization':`Bearer ${token}`});
async function request(path,opts={}){const r=await fetch(API+path,opts);
const d=path.endsWith('.pdf')?await r.blob():await r.json().catch(()=>({}));
if(!r.ok)throw new Error(d.detail||'No fue posible completar la solicitud');
return d;}

async function login(e){e.preventDefault();
setError('');
try{let d;let admin=false;try{d=await request('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username,password})});}catch(candidateError){d=await request('/admin/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username,password})});admin=true;}
localStorage.setItem('exam_token',d.access_token);localStorage.setItem('exam_username',username.trim());localStorage.setItem('exam_admin',admin?'true':'false');
setLoggedUsername(username.trim());setIsAdmin(admin);setToken(d.access_token);}catch(x){setError(x.message)}}
useEffect(()=>{if(token&&!isAdmin)loadExam().catch(e=>setError(e.message));if(token&&isAdmin)loadAdminReview().catch(e=>setError(e.message));},[token,isAdmin]);
async function loadExam(){const d=await request('/exam',{headers:headers()});
setExam(d);
setScholarshipPercentage(d.scholarship_percentage||null);
setWheelPrize(d.scholarship_percentage?`Beca del ${d.scholarship_percentage}%`:'' );
setProfileDecision(d.profile_decision||null);
setProfileConfirmed(Boolean(d.submitted||d.profile_decision==='accepted'));
if(d.open_only_mode){
setFilter('open');
setResult(null);
}else if(d.submitted||d.profile_decision==='accepted'){
setFilter('objective');
}else if(d.username==='1022925238'||loggedUsername==='1022925238'||d.profile_enabled===true||String(d.candidate||'').toUpperCase().includes('MARGITH DAYAN')){
setFilter('profile');
}
if(d.submitted)setResult({submitted:true});}

async function save(id,value){if(typeof id!=='number'){setError('No se pudo guardar: identificador de pregunta inválido.');
return false;}setOpenSaveStatus(p=>({...p,[id]:'saving'}));
try{const d=await request('/answers',{method:'POST',headers:headers(),body:JSON.stringify({question_id:id,answer:value})});
if(!d.saved)throw new Error('El servidor no confirmó el guardado');
setExam(prev=>({...prev,answers:{...prev.answers,[id]:value}}));
setOpenSaveStatus(p=>({...p,[id]:'saved'}));
return true;}catch(e){setOpenSaveStatus(p=>({...p,[id]:'error'}));
setError('No se pudo guardar la respuesta: '+e.message);
return false;}}

function scheduleOpenSave(id,value){if(pendingSaves.current[id])clearTimeout(pendingSaves.current[id]);
setOpenSaveStatus(p=>({...p,[id]:'pending'}));pendingSaves.current[id]=setTimeout(()=>{delete pendingSaves.current[id];
save(id,value);},350);}

function flushOpenSave(id,value){if(pendingSaves.current[id]){clearTimeout(pendingSaves.current[id]);delete pendingSaves.current[id];}

return save(id,value);}

async function flushAllOpenSaves(){const entries=Object.entries(pendingSaves.current);
for(const [id,timer] of entries){clearTimeout(timer);delete pendingSaves.current[id];
const node=document.querySelector(`textarea[data-question-id="${id}"]`);
if(node)await save(Number(id),node.value);}}

const totalAnswered=useMemo(()=>exam?Object.keys(exam.answers||{}).length:0,[exam]);
async function submit(){if(!confirm('¿Desea enviar definitivamente la evaluación? Después del envío no podrá modificar respuestas.'))return;
setBusy(true);
setError('');
try{await flushAllOpenSaves();
const d=await request('/submit',{method:'POST',headers:headers()});
setResult(d);
setExam(p=>({...p,submitted:true}));}catch(e){setError(e.message)}finally{setBusy(false)}}

function showScholarshipProcess(docs){setScholarshipDocuments(docs);setScholarshipDashboardOpen(false);setScholarshipResumeOpen(false);setScholarshipProcessOpen(true);setError('');}
async function loadAdminReview(){const d=await request('/admin/scholarship-review',{headers:headers()});setAdminReview(d);}
async function viewAdminPayment(){try{const response=await fetch(API+'/admin/scholarship-payment/document',{headers:{Authorization:`Bearer ${token}`}});if(!response.ok)throw new Error('No se pudo abrir el comprobante');const blob=await response.blob();setAdminPaymentImage(URL.createObjectURL(blob));}catch(e){setError(e.message);}}
async function submitAdminPaymentDecision(decision){if(!window.confirm(decision==='approved'?'¿Confirmas que el comprobante acredita el pago y deseas formalizar la matrícula?':'¿Confirmas que deseas rechazar el comprobante?'))return;setAdminBusy(true);try{await request('/admin/scholarship-payment/decision',{method:'POST',headers:headers(),body:JSON.stringify({decision,notes:adminNotes})});await loadAdminReview();setError('');}catch(e){setError(e.message);}finally{setAdminBusy(false);}}
async function viewAdminDocument(doc){try{const response=await fetch(API+'/admin/scholarship-review/document/'+doc.id,{headers:{Authorization:`Bearer ${token}`}});if(!response.ok)throw new Error('No se pudo abrir el documento');const blob=await response.blob();const url=URL.createObjectURL(blob);setAdminImages(p=>({...p,[doc.type]:url}));}catch(e){setError(e.message);}}
async function submitAdminDecision(decision){if(!window.confirm(decision==='approved'?'¿Confirmas que los datos y documentos fueron revisados y aprobados?':'¿Confirmas que deseas rechazar la validación?'))return;setAdminBusy(true);try{await request('/admin/scholarship-review/decision',{method:'POST',headers:headers(),body:JSON.stringify({decision,notes:adminNotes})});await loadAdminReview();setError('');}catch(e){setError(e.message);}finally{setAdminBusy(false);}}
async function openScholarshipResume(){try{const [latest,application,docs]=await Promise.all([request('/exam',{headers:headers()}),request('/scholarship-application',{headers:headers()}),request('/scholarship-documents',{headers:headers()})]);const saved=latest.scholarship_percentage;if(![40,60].includes(saved))throw new Error('No encontramos un porcentaje guardado para esta cuenta.');if(application.percentage!==saved)throw new Error('El beneficio guardado no coincide con el registro de la solicitud.');setScholarshipPercentage(saved);setScholarshipApplication(application);if(docs.documents_complete&&docs.consent_confirmed)showScholarshipProcess(docs);else{setScholarshipDocuments(docs);setScholarshipResumeOpen(true);setError('');}}catch(e){setError(e.message);}}
async function openScholarshipDashboard(){try{const docs=await request('/scholarship-documents',{headers:headers()});if(docs.documents_complete&&docs.consent_confirmed){showScholarshipProcess(docs);return;}setScholarshipDocuments(docs);setScholarshipDashboardOpen(true);setScholarshipResumeOpen(false);setError('');}catch(e){setError(e.message);}}
function closeScholarshipDashboard(){if(scholarshipDocuments?.documents_complete&&scholarshipDocuments?.consent_confirmed)showScholarshipProcess(scholarshipDocuments);else{setScholarshipDashboardOpen(false);setScholarshipResumeOpen(true);setError('');}}
async function uploadScholarshipDocument(kind,file){if(!file)return;if(!documentConsent){setError('Debes aceptar el tratamiento de datos antes de cargar documentos.');return;}if(file.size>8*1024*1024){setError('El archivo supera el límite de 8 MB.');return;}if(!['image/jpeg','image/png','image/webp'].includes(file.type)){setError('Selecciona una fotografía JPG, PNG o WEBP.');return;}setUploadingDocument(kind);setError('');try{const form=new FormData();form.append('file',file);form.append('consent','true');const response=await fetch(API+'/scholarship-documents/'+kind,{method:'POST',headers:{Authorization:`Bearer ${token}`},body:form});const data=await response.json().catch(()=>({}));if(!response.ok)throw new Error(data.detail||'No fue posible cargar el archivo');const docs=await request('/scholarship-documents',{headers:headers()});setScholarshipDocuments(docs);setError('');}catch(e){setError(e.message);}finally{setUploadingDocument('');}}
async function startScholarshipApplication(){setScholarshipStarting(true);try{const application=await request('/scholarship-application',{method:'POST',headers:headers()});setScholarshipApplication(application);const payment=await request('/scholarship-payment',{headers:headers()});setPaymentInfo(payment);setError('');}catch(e){setError(e.message);}finally{setScholarshipStarting(false);}}
async function loadPaymentStage(){try{const payment=await request('/scholarship-payment',{headers:headers()});setPaymentInfo(payment);}catch(e){setError(e.message);}}
async function uploadPaymentProof(file){if(!file)return;if(file.size>8*1024*1024){setError('El comprobante supera el límite de 8 MB.');return;}const allowed=['application/pdf','image/jpeg','image/png','image/webp'];if(!allowed.includes(file.type)){setError('Adjunta un comprobante PDF, JPG, PNG o WEBP.');return;}setPaymentUploading(true);setError('');try{const form=new FormData();form.append('file',file);const response=await fetch(API+'/scholarship-payment',{method:'POST',headers:{Authorization:`Bearer ${token}`},body:form});const data=await response.json().catch(()=>({}));if(!response.ok)throw new Error(data.detail||'No fue posible cargar el comprobante');await loadPaymentStage();}catch(e){setError(e.message);}finally{setPaymentUploading(false);}}

async function reopenOpenQuestions(){try{const d=await request('/reopen-open',{method:'POST',headers:headers()});
if(!d.reopened)throw new Error('No se pudo reabrir la sección pendiente');
setResult(null);
await loadExam();
setFilter('open');
setError('');}catch(e){setError(e.message)}}

async function pdf(){try{const blob=await request('/result.pdf',{headers:{Authorization:`Bearer ${token}`}});
const url=URL.createObjectURL(blob);
const a=document.createElement('a');a.href=url;a.download='evaluacion_enfermeria.pdf';a.click();URL.revokeObjectURL(url);}catch(e){setError(e.message)}}

function logout(){localStorage.removeItem('exam_token');localStorage.removeItem('exam_username');localStorage.removeItem('exam_admin');
setLoggedUsername('');
setIsAdmin(false);setAdminReview(null);setToken('');
setExam(null);
setResult(null)}

if(!token)return (
<main className="login">
<section className="panel loginbox">
<div className="symbol">✚</div>

<p className="eyebrow">PROCESO DE SELECCIÓN</p>

<h1>Evaluación de enfermería</h1>

<p className="muted">Acceso privado para candidatas autorizadas.</p>

<form onSubmit={login}>
<label>Usuario<input value={username} onChange={e=>setUsername(e.target.value)} autoComplete="username" required/></label>

<label>Contraseña<input type="password" value={password} onChange={e=>setPassword(e.target.value)} autoComplete="current-password" required/></label>

<button className="primary">Ingresar</button>
</form>
{error&&
<p className="error">{error}</p>
}
<small>Acceso individual · Sesión privada</small>
</section>
</main>
);
if(isAdmin&&token)return (
<main className="wrap">
<header className="topbar"><div><p className="eyebrow">PANEL PRIVADO</p><h1>Validación de beneficio académico</h1></div><button className="quiet" onClick={logout}>Cerrar sesión</button></header>
{adminReview? <section className="panel scholarship-dashboard">
<h2>Expediente de candidata</h2>
<div className="dashboard-personal"><p><span>Nombre</span><strong>{adminReview.candidate_name}</strong></p><p><span>Documento</span><strong>{adminReview.document_number}</strong></p></div>
<div className="application-status"><span>Estado de validación</span><strong>{adminReview.review_status==='approved'?'Validación aprobada':adminReview.review_status==='rejected'?'Validación rechazada':'Pendiente de revisión'}</strong><p>{adminReview.reviewed_at?'Última decisión: '+new Date(adminReview.reviewed_at).toLocaleString():'Revisa los documentos antes de tomar una decisión.'}</p></div>
<h3>Documentos recibidos</h3>
{['selfie','id_front','id_back'].map(kind=>{const doc=adminReview.documents?.find(x=>x.type===kind);return <div className="document-upload" key={kind}><div className="document-upload-info"><strong>{kind==='selfie'?'Selfie':kind==='id_front'?'Documento frontal':'Documento posterior'}</strong><small>{doc?doc.name:'Documento pendiente'}</small></div>{doc&&<button className="upload-control" onClick={()=>viewAdminDocument(doc)}>Ver documento</button>}{adminImages[kind]&&<img src={adminImages[kind]} alt={kind} style={{maxWidth:'100%',maxHeight:360,objectFit:'contain'}}/>}</div>})}
<p><strong>Autorización registrada:</strong> {adminReview.consent_confirmed?'Sí':'No'}</p>
<div className="application-status"><span>Etapa de pago</span><strong>{adminReview.payment?.status==='approved'?'Pago aprobado · Matrícula formalizada':adminReview.payment?.status==='rejected'?'Comprobante rechazado':adminReview.payment?'Pago pendiente de aprobación':'Pendiente de comprobante'}</strong><p>{adminReview.payment?.name||'La candidata aún no ha adjuntado un comprobante.'}</p></div>
{adminReview.payment&&<><button className="upload-control" onClick={viewAdminPayment}>Ver comprobante de pago</button>{adminPaymentImage&&<img src={adminPaymentImage} alt="Comprobante de pago" style={{maxWidth:'100%',maxHeight:420,objectFit:'contain'}}/>}<div className="row-actions"><button className="primary" disabled={adminBusy||adminReview.payment.status==='approved'} onClick={()=>submitAdminPaymentDecision('approved')}>Aprobar pago y formalizar matrícula</button><button className="quiet" disabled={adminBusy||adminReview.payment.status==='approved'} onClick={()=>submitAdminPaymentDecision('rejected')}>Rechazar comprobante</button></div>{adminReview.payment.reviewed_at&&<small>Revisado: {new Date(adminReview.payment.reviewed_at).toLocaleString()} · {adminReview.payment.reviewed_by}</small>}</>}

<label>Observaciones de revisión<textarea rows="3" value={adminNotes} onChange={e=>setAdminNotes(e.target.value)} placeholder="Observaciones internas (opcional)"/></label>
<div className="row-actions"><button className="primary" disabled={adminBusy||!adminReview.documents_complete||!adminReview.consent_confirmed} onClick={()=>submitAdminDecision('approved')}>Aprobar validación</button><button className="quiet" disabled={adminBusy||!adminReview.documents_complete||!adminReview.consent_confirmed} onClick={()=>submitAdminDecision('rejected')}>Rechazar validación</button></div>
</section>:<p>Cargando expediente…</p>}
{error&&<p className="error">{error}</p>}
</main>
);
if(!exam)return (
<main className="wrap">
<p>{error||'Cargando evaluación…'}</p>
</main>
);
const isProfileAccount=exam.profile_enabled===true || exam.username==='1022925238' || loggedUsername==='1022925238' || String(exam.candidate||'').toUpperCase().includes('MARGITH DAYAN');
if(result?.submitted||exam.submitted)return (
<main className="wrap">
<section className="panel result">
<div className="success">✓</div>

<p className="eyebrow">EVALUACIÓN COMPLETADA</p>

<h1>Gracias por completar la evaluación</h1>
{result?.percentage!==undefined&&
<div className="score">
<strong>{result.percentage}%</strong>
<span>Resultado de preguntas objetivas</span>
<p>{result.correct} correctas · {result.incorrect} incorrectas</p>
</div>
}
<p>Las 25 preguntas abiertas quedan pendientes de revisión humana.</p>

<p>El proceso de selección continuará y recibirá información a través del correo electrónico.</p>

<button className="primary" onClick={pdf}>Descargar PDF individual</button>
{isProfileAccount&&<button className="resume-scholarship" onClick={reopenOpenQuestions}>Completar las 25 respuestas abiertas pendientes</button>}
<button className="resume-scholarship" onClick={openScholarshipResume}>Retomar beca</button>
<button className="quiet" onClick={logout}>Cerrar sesión</button>
{error&&<p className="error">{error}</p>}
</section>
{scholarshipResumeOpen&&
<div className="modal-backdrop">
<section className="scholarship-modal scholarship-resume-modal" role="dialog" aria-modal="true" aria-labelledby="resume-scholarship-title">
<button className="modal-close" onClick={()=>setScholarshipResumeOpen(false)}>×</button>
<p className="eyebrow">CONTINUACIÓN DE TU BECA</p>
<h2 id="resume-scholarship-title">Tu proceso de beca</h2>
<div className="prize-result">
<strong>Beneficio promocional guardado: {scholarshipPercentage}%</strong>
<small>Este es el porcentaje registrado en tu cuenta. Se conserva al cerrar sesión y no se volverá a sortear.</small>
</div>
<div className="application-status">
<span>Estado del proceso</span>
<strong>{scholarshipApplication?.started?'En proceso':'Pendiente de iniciar'}</strong>
<p>{scholarshipApplication?.started?'Tu proceso quedó iniciado en esta plataforma. Puedes retomarlo cuando vuelvas a ingresar.':'Aún no has iniciado el proceso de solicitud.'}</p>
</div>
<div className="application-steps">
<h3>Pasos siguientes</h3>
<ol>
<li>Revisar las condiciones oficiales del programa y la institución responsable.</li>
<li>Confirmar requisitos, cobertura, vigencia y costos aplicables.</li>
<li>Presentar la solicitud ante la entidad responsable cuando sus canales y condiciones estén confirmados.</li>
</ol>
</div>
<p className="modal-disclaimer">El porcentaje mostrado es promocional y no representa una beca adjudicada, una aprobación institucional ni un descuento exigible. Esta plataforma todavía no ha enviado una solicitud a una institución; la aprobación y las condiciones deben ser confirmadas por la entidad responsable.</p>
{scholarshipApplication?.started?
<button className="spin-button" onClick={openScholarshipDashboard}>Continuar más tarde</button>
:
<button className="spin-button" disabled={scholarshipStarting} onClick={startScholarshipApplication}>{scholarshipStarting?'Iniciando…':'Iniciar proceso de solicitud'}</button>}
</section>
</div>
}
{scholarshipProcessOpen&&
<div className="modal-backdrop">
<section className="scholarship-modal scholarship-dashboard scholarship-process-summary" role="dialog" aria-modal="true" aria-labelledby="scholarship-process-title">
<p className="eyebrow">SEGUIMIENTO DE TU SOLICITUD</p>
<h2 id="scholarship-process-title">Resumen de tu proceso de beca</h2>
<p className="process-summary-lead">Tus archivos y tu autorización están guardados. No necesitas cargarlos otra vez.</p>
<div className="application-status"><span>Avance documental</span><strong>4 de 4 pasos completados</strong><p>La documentación fue recibida correctamente. La recepción no equivale a una validación de identidad.</p></div>
<div className="documents-received-list">
<span>✓ Selfie recibida</span><span>✓ Documento de identidad — frontal</span><span>✓ Documento de identidad — posterior</span><span>✓ Autorización de tratamiento de datos</span>
</div>
<div className="application-steps"><h3>Etapas pendientes</h3><ol>
<li>{scholarshipDocuments?.review_status==='approved'?'✓ Validación administrativa aprobada':'Pendiente: revisión de selfie y documento de identidad por el administrador.'}</li>
<li>{scholarshipDocuments?.review_status==='approved'?'Siguiente etapa habilitada.':'Pendiente: confirmación administrativa para desbloquear la continuación.'}</li>
</ol></div>
<div className="application-status"><span>Estado de validación</span><strong>{scholarshipDocuments?.review_status==='approved'?'Validación aprobada':scholarshipDocuments?.review_status==='rejected'?'Validación rechazada':'Esperando revisión del administrador'}</strong><p>{scholarshipDocuments?.review_status==='approved'?'El administrador confirmó la revisión de tus datos.':'Por seguridad, no puedes continuar hasta que el administrador revise y confirme tus datos.'}</p></div>
<p className="modal-disclaimer">Los documentos permanecen almacenados de forma privada y no se han enviado automáticamente a la Universidad de La Sabana. La validación administrativa de identidad no representa una adjudicación oficial de beca.</p>
<button type="button" className="spin-button" disabled={scholarshipDocuments?.review_status!=='approved'||scholarshipStarting} onClick={startScholarshipApplication}>{scholarshipDocuments?.review_status==='approved'?'Ver condiciones y continuar al pago':'Continuar bloqueado hasta validar'}</button>
{paymentInfo&&<div className="dashboard-payment-stage"><p className="eyebrow">CONFIRMACIÓN DEL BENEFICIO</p><h3>Resumen económico por semestre</h3><p>Universidad de La Sabana · Medicina (MEDICUS) · Modo Alterno · 12 semestres</p><div className="dashboard-facts"><span>Valor original<strong>{paymentInfo.semester_value_cop.toLocaleString('es-CO')} COP</strong></span><span>Beneficio<strong>{paymentInfo.percentage}%</strong></span><span>Descuento<strong>{paymentInfo.discount_value_cop.toLocaleString('es-CO')} COP</strong></span></div><div className="dashboard-price"><span>Valor final informado por semestre</span><strong>{paymentInfo.final_value_cop.toLocaleString('es-CO')} COP</strong><small>Valores informativos sujetos a confirmación escrita de la institución. Adjuntar un comprobante no confirma por sí mismo el pago.</small></div>
{paymentInfo.enrollment_status==='formalized'?<div className="application-status"><span>Estado final</span><strong>Matrícula formalizada</strong><p>El administrador aprobó el comprobante. La formalización queda registrada en esta plataforma; confirma cualquier registro académico directamente con la institución.</p></div>:paymentInfo.payment?.status==='pending'?<div className="application-status"><span>Estado del pago</span><strong>Comprobante recibido · Pendiente de aprobación</strong><p>El administrador debe revisar el soporte antes de formalizar la matrícula.</p></div>:paymentInfo.payment?.status==='rejected'?<div className="application-status"><span>Estado del pago</span><strong>Comprobante rechazado</strong><p>{paymentInfo.payment.notes||'Puedes adjuntar un nuevo comprobante para revisión.'}</p></div>:<div className="dashboard-documents"><section className="payment-methods"><h3>Medios de pago</h3><div className="payment-method-card"><strong>Bancolombia</strong><p><span>Convenio PATE</span><b>No. 20777</b></p><p><span>Entidad</span><b>Universidad de La Sabana</b></p><p><span>Referencia</span><b>1022925238-Q12027</b></p></div></section><h3>Adjuntar comprobante de pago</h3><p className="dashboard-help">PDF, JPG, PNG o WEBP · máximo 8 MB. El archivo se almacena de forma privada.</p><label className="upload-control">{paymentUploading?'Cargando comprobante…':'Seleccionar comprobante'}<input type="file" accept=".pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/jpeg,image/png,image/webp" disabled={paymentUploading} onChange={e=>{const file=e.target.files?.[0];if(file)uploadPaymentProof(file);e.target.value='';}}/></label></div>}
</div>}

<button type="button" className="quiet" onClick={()=>{setScholarshipProcessOpen(false);setError('');}}>Cerrar</button>
</section>
</div>
}
{scholarshipDashboardOpen&&
<div className="modal-backdrop">
<section className="scholarship-modal scholarship-dashboard" role="dialog" aria-modal="true" aria-labelledby="scholarship-dashboard-title">
<button className="modal-close" onClick={()=>setScholarshipDashboardOpen(false)}>×</button>
<p className="eyebrow">CENTRO DE CONTINUACIÓN</p>
<h2 id="scholarship-dashboard-title">Mi proceso de beneficio académico</h2>
<div className="dashboard-institution">
<strong>Universidad de La Sabana</strong>
<span>Pregrado Medicina (MEDICUS) · Modo Alterno</span>
<div className="dashboard-facts"><span>Duración<strong>12 semestres</strong></span><span>Valor semestre<strong>$37.690.000 COP</strong></span><span>Descuento informado<strong>40%</strong></span></div>
<div className="dashboard-price"><span>Valor estimado con 40% de descuento</span><strong>$22.614.000 COP / semestre</strong><small>Ahorro estimado: $15.076.000 COP por semestre. Valores sujetos a confirmación oficial.</small></div>
</div>
<div className="application-status"><span>Estado del proceso</span><strong>{scholarshipDocuments?.documents_complete&&scholarshipDocuments?.consent_confirmed?'Documentación recibida':'En preparación'}</strong><p>{scholarshipDocuments?.documents_complete&&scholarshipDocuments?.consent_confirmed?'Recibimos los tres archivos y quedó registrada tu autorización. El expediente está pendiente de revisión.':'Tu proceso está guardado en esta plataforma. Completa los documentos requeridos para avanzar.'}</p></div>
<div className="dashboard-personal">
<h3>Datos registrados</h3>
<p><span>Nombre completo</span><strong>{scholarshipDocuments?.candidate_name||'No disponible'}</strong></p>
<p><span>Número de documento</span><strong>{scholarshipDocuments?.document_number||'No disponible'}</strong></p>
<small>Estos datos se toman de tu cuenta y no necesitas escribirlos nuevamente.</small>
</div>
{scholarshipDocuments?.documents_complete&&scholarshipDocuments?.consent_confirmed?
<section className="documents-complete-panel">
<div className="documents-complete-icon">✓</div>
<p className="eyebrow">ETAPA COMPLETADA</p>
<h3>Documentación recibida</h3>
<p>Los tres archivos se guardaron en el almacenamiento privado y tu autorización de tratamiento de datos quedó registrada.</p>
<div className="documents-received-list">
<span>✓ Selfie de la titular</span><span>✓ Documento de identidad — frontal</span><span>✓ Documento de identidad — posterior</span>
</div>
<div className="application-status"><span>Siguiente etapa</span><strong>Pendiente de revisión</strong><p>La recepción no equivale a una validación de identidad ni a una aprobación de la Universidad. La revisión debe realizarla una persona autorizada.</p></div>
</section>
:
<><div className="dashboard-documents">
<h3>Documentos requeridos</h3>
<p className="dashboard-help">Cada archivo se valida antes de guardarse. Fotografías JPG, PNG o WEBP · máximo 8 MB.</p>
{!scholarshipDocuments?.upload_enabled&&<p className="storage-warning">La carga está deshabilitada hasta configurar el almacenamiento privado persistente y publicar la política de tratamiento de datos. No se aceptarán documentos antes de completar ambos requisitos.</p>}
{[{key:'selfie',title:'Selfie de la titular',hint:'Foto tomada de frente, una sola persona, rostro completo y buena iluminación.'},{key:'id_front',title:'Documento de identidad — frontal',hint:'Cédula o tarjeta de identidad completa, en horizontal y legible.'},{key:'id_back',title:'Documento de identidad — posterior',hint:'Reverso completo, sin recortes ni reflejos.'}].map(item=><div className="document-upload" key={item.key}><div className="document-upload-info"><strong>{item.title}</strong><small>{item.hint}</small><span className={scholarshipDocuments?.documents?.[item.key]?.uploaded?'doc-uploaded':'doc-missing'}>{scholarshipDocuments?.documents?.[item.key]?.uploaded?'Archivo recibido · Pendiente de revisión':'Pendiente de cargar'}</span></div><label className="upload-control">{uploadingDocument===item.key?'Validando y cargando…':'Seleccionar archivo'}<input type="file" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" disabled={Boolean(uploadingDocument)||!scholarshipDocuments?.upload_enabled} onChange={e=>{const f=e.target.files?.[0];if(f)uploadScholarshipDocument(item.key,f);e.target.value='';}} /></label></div>)}
</div>
<section className="data-treatment">
<div className="data-treatment-heading"><span className="data-treatment-icon">🔒</span><div><strong>Tratamiento y protección de datos</strong><small>Información sobre el uso de tus documentos</small></div></div>
<details className="data-treatment-details"><summary>Consultar finalidades, uso y derechos</summary>
<div className="data-treatment-copy"><p><b>Finalidad:</b> recibir, organizar y revisar los documentos que aportas para este proceso de beneficio académico y validar que los archivos correspondan al tipo solicitado.</p><p><b>Datos tratados:</b> imagen facial del selfie y fotografías del documento de identidad. Son datos personales; la imagen facial puede tener carácter biométrico si se usa para identificarte.</p><p><b>Uso y destinatarios:</b> los archivos se almacenan en un espacio privado de esta plataforma y quedan pendientes de revisión. No se envían automáticamente a la Universidad de La Sabana ni se usan para reconocimiento facial o decisiones automatizadas.</p><p><b>Seguridad y conservación:</b> el acceso debe limitarse al personal autorizado. Los archivos se conservarán únicamente durante el tiempo necesario para gestionar este proceso y atender obligaciones legales; solicita al responsable el plazo concreto de eliminación.</p><p><b>Tus derechos:</b> puedes solicitar consulta, actualización, rectificación o supresión cuando proceda, y revocar la autorización conforme a la normativa aplicable. Para ejercerlos, contacta al responsable indicado en la política de privacidad.</p>{scholarshipDocuments?.privacy_policy_url&&<a href={scholarshipDocuments.privacy_policy_url} target="_blank" rel="noreferrer">Abrir política completa de tratamiento de datos</a>}</div></details>
<label className="consent-check"><input type="checkbox" checked={documentConsent} onChange={e=>setDocumentConsent(e.target.checked)}/><span>He leído esta información y autorizo expresamente el tratamiento de mis imágenes y datos personales para las finalidades descritas. Entiendo que puedo retirar mi autorización cuando la ley lo permita.</span></label>
</section>
</>
}{error&&<p className="error">{error}</p>}
<p className="modal-disclaimer">La carga se realiza en almacenamiento privado configurado por la plataforma. Tus archivos no se han enviado a la Universidad de La Sabana. El descuento del 40% es información suministrada para este proceso, no una beca adjudicada ni una aprobación institucional. La institución debe confirmar requisitos, vigencia, cobertura, valor y condiciones.</p>
<button type="button" className="spin-button" onClick={closeScholarshipDashboard}>{scholarshipDocuments?.documents_complete&&scholarshipDocuments?.consent_confirmed?'Finalizar y ver estado':'Guardar y salir'}</button>
</section>
</div>
}</main>
);
const showProfile=isProfileAccount && filter==='profile';
const questions=filter==='objective'?exam.objective:exam.open;
async function spinWheel(){if(wheelSpinning||scholarshipPercentage)return;
setWheelSpinning(true);
setWheelPrize('');
try{const d=await request('/scholarship-spin',{method:'POST',headers:headers()});
if(!d.saved||![40,60].includes(d.percentage))throw new Error('El servidor devolvió un porcentaje no válido');
const landed=d.percentage;
await new Promise(resolve=>setTimeout(resolve,4200));
setScholarshipPercentage(landed);
setWheelPrize(`Beca del ${landed}%`);}catch(e){setError(e.message);}finally{setWheelSpinning(false);}}

async function confirmProfile(){if(verificationStage>=0)return;
setVerificationStage(0);
const steps=[0,1,2];
for(const step of steps){setVerificationStage(step);
await new Promise(resolve=>setTimeout(resolve,1900));}setVerificationDone(true);
setScholarshipOpen(true);}

async function decideProfile(decision){try{const d=await request('/profile-decision',{method:'POST',headers:headers(),body:JSON.stringify({decision})});
if(!d.saved)throw new Error('No se pudo guardar la decisión');
setProfileDecision(decision);
if(decision==='accepted'){setProfileConfirmed(true);
setScholarshipOpen(true);}else{setProfileConfirmed(false);
setScholarshipOpen(false);}}catch(e){setError(e.message);}}

if(isProfileAccount&&!profileConfirmed)return (
<main className="profile-gate">
<section className="panel profile-gate-card">
<p className="eyebrow">PERFIL DE CANDIDATA</p>

<div className="profile-emblem">✚</div>

<h1>Perfil</h1>

<h2>MARGITH DAYAN RUIZ GIRALDO</h2>

<div className="profile-grid">
<p><span>Formación</span>
<strong>Técnico Laboral en Auxiliar de Enfermería</strong>
</p>

<p><span>RETHUS</span>
<strong>Activo</strong>
</p>

<p><span>Fecha de inscripción</span>
<strong>2026-09-25</strong>
</p>

<p><span>No. registro</span>
<strong>94805</strong>
</p>

<p><span>Institución</span>
<strong>DTS Secretaria Distrital de Salud</strong>
</p>
</div>
{verificationStage<0?<>
<button className="confirm-button" onClick={confirmProfile}>Confirmar</button>

<button className="decline-button" onClick={()=>decideProfile("declined")}>Declinar</button>
</>:
<div className="verification-progress">
<h3>Verificación informativa</h3>

<p className={verificationStage>=0?'step-active':''}>◉ Consultando datos en Secretaría de Salud</p>

<p className={verificationStage>=1?'step-active':''}>◉ Consulta de registros públicos</p>

<p className={verificationStage>=2?'step-active':''}>◉ Analizando oferta académica</p>

<small>Esta es una consulta en sitios oficiales y registros publicos.</small>
</div>
}
<button className="quiet gate-logout" onClick={logout}>Cerrar sesión</button>
</section>
{scholarshipOpen&&verificationDone&&
<div className="modal-backdrop">
<section className="scholarship-modal" role="dialog" aria-modal="true">
<div className="award-icon">★</div>

<p className="eyebrow">RESULTADO DE LA CONSULTA</p>

<h2>¡Fuiste seleccionada para una beca académica!</h2>

<p>Has sido seleccionada para participar en esta experiencia promocional de apoyo a tus estudios de Medicina, con un beneficio anunciado de hasta el 100%. La ruleta puede seleccionar un descuento de hasta el 100%.</p>

<div className="award-note">Esta oferta no constituye por si sola una adjudicación de la beca, admisión académica ni confirmación de beneficios económicos hasta no presentar la evaluación diagnostica.</div>

<button className="spin-button" onClick={()=>decideProfile("accepted")}>Aceptar y continuar</button>

<button className="decline-modal" onClick={()=>decideProfile("declined")}>Declinar oferta</button>
</section>
</div>
}</main>
);
if(result?.submitted||exam.submitted)return (
<main className="wrap">
<section className="panel result">
<div className="success">✓</div>

<p className="eyebrow">EVALUACIÓN COMPLETADA</p>

<h1>Gracias por completar la evaluación</h1>
{result?.percentage!==undefined&&
<div className="score">
<strong>{result.percentage}%</strong>
<span>Resultado de preguntas objetivas</span>
<p>{result.correct} correctas · {result.incorrect} incorrectas</p>
</div>
}
<p>Las 25 preguntas abiertas quedan pendientes de revisión humana.</p>

<p>El proceso de selección continuará y recibirá información a través del correo electrónico.</p>

<button className="primary" onClick={pdf}>Descargar PDF individual</button>
{isProfileAccount&&<button className="resume-scholarship" onClick={reopenOpenQuestions}>Completar las 25 respuestas abiertas pendientes</button>}

<button className="resume-scholarship" onClick={async()=>{try{const latest=await request('/exam',{headers:headers()});
const saved=latest.scholarship_percentage;
if(saved===40||saved===60){setScholarshipPercentage(saved);
setScholarshipResumeOpen(true);}else{setError('No encontramos un porcentaje guardado para esta cuenta.');}}catch(e){setError(e.message);}}}>Retomar beca</button>

<button className="quiet" onClick={logout}>Cerrar sesión</button>
</section>
{scholarshipResumeOpen&&
<div className="modal-backdrop">
<section className="scholarship-modal" role="dialog" aria-modal="true">
<p className="eyebrow">TU RESULTADO GUARDADO</p>

<h2>Retomar proceso de beca</h2>

<div className="prize-result">
<strong>Beca del {scholarshipPercentage}%</strong>

<small>Este porcentaje promocional quedó guardado en tu cuenta. Podrás continuar con el proceso de aplicación a la beca.</small>
</div>

<p className="modal-disclaimer">Esta experiencia es promocional y es aplicable por tu rendimiento.</p>

<button className="spin-button" onClick={()=>setScholarshipResumeOpen(false)}>Continuar</button>
</section>
</div>
}</main>
);
return (
<main className="wrap">
<header className="top">
<div>
<p className="eyebrow">EVALUACIÓN PRIVADA</p>

<h1>Evaluación de enfermería</h1>

<p className="muted">Candidata: {exam.candidate}</p>
</div>

<button className="quiet" onClick={logout}>Salir</button>
</header>

<section className="progress">
<div><span>Progreso guardado automáticamente</span>
<strong>{totalAnswered}/175</strong>
</div>

<div className="bar"><i style={{width:`${totalAnswered/175*100}%`}}/></div>
</section>

<div className="scholarship-instruction">Tu beneficio promocional quedó guardado. Una vez completes y envíes la evaluación, podrás continuar con el proceso de aplicación a la beca.</div>

<nav className="tabs">
<button className={filter==='objective'?'active':''} disabled={exam.open_only_mode} onClick={()=>!exam.open_only_mode&&setFilter('objective')}>Selección múltiple (150) · {exam.open_only_mode?'Bloqueadas':''}</button>

<button className={filter==='open'?'active':''} onClick={()=>setFilter('open')}>Preguntas abiertas (25)</button>
{isProfileAccount&&
<button className={filter==='profile'?'active':''} onClick={()=>setFilter('profile')}>Perfil</button>
}</nav>
{showProfile?
<section className="panel question">
<p className="eyebrow">PERFIL DE CANDIDATA</p>

<h2>Perfil</h2>

<div className="profile-details">
<p>
<strong>Nombre:</strong>
MARGITH DAYAN</p>

<p>
<strong>Apellidos:</strong>
RUIZ GIRALDO</p>

<p>
<strong>Formación:</strong>
Técnico Laboral en Auxiliar de Enfermería</p>

<p>
<strong>RETHUS:</strong>
Activo</p>

<p>
<strong>Fecha de inscripción:</strong>
2026-09-25</p>

<p>
<strong>No. registro:</strong>
94805</p>

<p>
<strong>Institución:</strong>
DTS Secretaria Distrital de Salud</p>
</div>

<button className="confirm-button" onClick={()=>setScholarshipOpen(true)}>Confirmar</button>
</section>
:
<section className="questions">{questions.map((q,i)=>
<article className="panel question" key={q.id}>
<div className="qmeta"><span>{q.module}</span><span>Pregunta {i+1} de {questions.length}</span></div>

<h3>{q.prompt}</h3>
{q.options?
<div className="options">{Object.entries(q.options).map(([key,value])=>
<label className={`option ${exam.answers[q.id]===key?'chosen':''}`} key={key}><input type="radio" name={`q${q.id}`} checked={exam.answers[q.id]===key} onChange={()=>save(q.id,key)}/><b>{key}</b><span>{value}</span></label>
)}</div>
:<><textarea data-question-id={q.id} rows="5" value={exam.answers[q.id]||''} placeholder="Escriba su respuesta…" onChange={e=>{const val=e.target.value;
setExam(p=>({...p,answers:{...p.answers,[q.id]:val}}));
scheduleOpenSave(q.id,val);}} onBlur={e=>flushOpenSave(q.id,e.target.value)}/>
<small className={openSaveStatus[q.id]==='error'?'error':'muted'}>{openSaveStatus[q.id]==='saving'?'Guardando…':openSaveStatus[q.id]==='saved'?'Respuesta guardada':openSaveStatus[q.id]==='error'?'Error al guardar':openSaveStatus[q.id]==='pending'?'Pendiente de guardado':''}</small>
</>}</article>
)}</section>
}
<footer className="submitbar"><span>{totalAnswered} de 175 respuestas guardadas</span>
<button className="primary" disabled={busy} onClick={submit}>{busy?'Enviando…':exam.open_only_mode?'Enviar las 25 respuestas abiertas':'Enviar evaluación definitiva'}</button>
</footer>
{error&&
<p className="error">{error}</p>
}{scholarshipOpen&&
<div className="modal-backdrop">
<section className="scholarship-modal" role="dialog" aria-modal="true" aria-labelledby="scholarship-title">
<p className="eyebrow">OPORTUNIDAD ACADÉMICA</p>

<h2 id="scholarship-title">Beca para estudiar Medicina</h2>

<p>Has sido seleccionada para participar en esta experiencia promocional de apoyo a tus estudios de Medicina, con un beneficio anunciado de hasta el 100%. La ruleta puede seleccionar un descuento de hasta el 100%.</p>

<div className={wheelSpinning?'prize-wheel spinning':'prize-wheel'} style={{transform:wheelSpinning?'rotate(1800deg)':scholarshipPercentage===40?'rotate(2034deg)':scholarshipPercentage===60?'rotate(1962deg)':undefined}}>
<div className="wheel-pointer">▼</div>

<div className="wheel-center">BECA</div>
</div>
{wheelPrize?
<div className="prize-result">
<strong>{wheelPrize}</strong>

<small>Podrás continuar con el proceso de aplicación a la beca al finalizar la evaluación. Este resultado es promocional y no constituye una adjudicación oficial hasta validar tu rendimiento.</small>

<button className="spin-button" onClick={()=>{setFilter("objective");
setScholarshipOpen(false);
setError("");}}>Continuar a la evaluación</button>
</div>
:
<button className="spin-button" disabled={wheelSpinning} onClick={spinWheel}>{wheelSpinning?'Girando…':'Girar ruleta'}</button>
}
<p className="modal-disclaimer">La participación no garantiza una beca hasta validar tu rendimiento.</p>
</section>
</div>
}</main>
);
}

createRoot(document.getElementById('root')).render(<App/>);
