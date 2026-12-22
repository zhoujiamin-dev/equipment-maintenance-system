<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import api from '../utils/request'

type Device = {id:number;equipmentName:string;equipmentNo:string;status:string}
type Part = {name:string;stock:number}
type Draft = {draft:string;digest:string;content:{device:number;description:string;title:string;evidence:string}}
type Report = {
  experience?:{order:number;cause:string;solution:string}[]
  evidence_map?:{cause:string;refs:number[]}[]
  facts:string;possible:string[];steps:string[];risk:string;parts:Part[];mode:string;recommend_order:boolean
  sources:{version:string;source:string;text:string;chunk:number}[]
}
type Result = {
  answer?:string;history?:{input:string;outcome:string}[];report?:Partial<Report>;draft?:Draft
  errors?:string[];results?:Record<string,unknown> & {create_repair_order?:{orderId:number}}
}
const devices=ref<Device[]>([]), device=ref<number>(), message=ref(''), busy=ref(false)
const canWrite=['ADMIN','WORKER'].includes(localStorage.getItem('role') || '')
const problem=ref('')
const current=computed(()=>devices.value.find(d=>d.id===device.value))
const result=ref<Result>({}), phases=ref<string[]>([]), dialog=ref(false)
const key='maintenance.sessions.'+localStorage.getItem('userId')
type Session={id:string;device:number;date:string}
const sessions=ref<Session[]>(JSON.parse(localStorage.getItem(key)||'[]'))
const session=ref(crypto.randomUUID() as string)
const labels:Record<string,string>={connected:'已连接业务工具',identify:'识别故障信息',observe:'读取业务记录',assess:'核对工具结果',
diagnose:'核对维修资料',draft:'已生成草稿',approve:'已处理确认',commit:'已处理建单请求',finish:'本轮结束',
get_device_info:'设备档案',query_spare_parts:'备件库存',search_maintenance_history:'维修历史',
get_repair_order:'工单详情',create_repair_order:'建单结果'}
let controller:AbortController|undefined
function reset(){
 session.value=crypto.randomUUID()
 result.value={}
 phases.value=[]
 message.value=''
 problem.value=''
 dialog.value=false
}
async function open(s:Session){
 device.value=s.device
 reset()
 session.value=s.id
 await send('restore')
}
function receive(data:Result & {stage:string;message?:string;tools?:string[];ok?:boolean;plan?:string[]}){
 if(data.stage==='error'){ problem.value=data.message || '任务失败';return }
 if(data.stage==='result'){
   result.value=data
   dialog.value=!!data.draft
   return
 }
 if(data.stage==='identify' && data.plan?.length) {
   phases.value.push('计划　'+data.plan.map(t=>labels[t]).join(' → '))
   return
 }
 phases.value.push(data.stage==='observe'? (data.tools||[]).map(t=>labels[t]+(data.ok===false?'失败':'')).join(' · ') : labels[data.stage]||data.stage)
}
async function send(action:string){
 if(!device.value || busy.value || (action==='ask'&&!message.value.trim()))return
 busy.value=true
 phases.value=[]
 controller=new AbortController()
 const id=session.value
 const draft=result.value.draft
 problem.value=''
 result.value={history:result.value.history}
 sessions.value=[{id,device:device.value,date:new Date().toLocaleString()},...sessions.value.filter(s=>s.id!==id)].slice(0,30)
 localStorage.setItem(key,JSON.stringify(sessions.value))
 dialog.value=false
 try{
  const response=await fetch(api.defaults.baseURL+'/agent/stream',{
    method:'POST',signal:controller.signal,
    headers:{'Content-Type':'application/json',Authorization:'Bearer '+localStorage.getItem('token')},
    body:JSON.stringify({device:device.value,session_id:id,action,message:action==='ask'?message.value.trim():'',
     draft:draft?.draft,digest:draft?.digest})
  })
  if(!response.ok || !response.body || !response.headers.get('content-type')?.includes('text/event-stream'))
    throw new Error('会话异常，请检查登录状态')
  const reader=response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer=''
  for(;;){
    const {done,value}=await reader.read()
    if(done)break
    buffer+=value
    const lines=buffer.split('\n')
    buffer=lines.pop()||''
    for(const line of lines)if(line.startsWith('data: '))receive(JSON.parse(line.slice(6)))
  }
  if(!problem.value && action==='ask') message.value=''
 }catch{problem.value='连接中断，请恢复会话核对进度'}
 finally{busy.value=false}
}
onMounted(async()=>{devices.value=(await api.get('/equipment/list')).data.data})
</script>

<template>
<section class="diagnosis">
 <aside>
  <h2>智能诊断</h2>
  <el-select v-model="device" filterable placeholder="选择设备" :disabled="busy" @change="reset">
   <el-option v-for="d in devices" :key="d.id" :value="d.id" :label="d.equipmentName+' · '+d.equipmentNo"/>
  </el-select>
  <p v-if="current">{{current.equipmentNo}}　{{current.status}}</p>
  <el-button type="primary" plain :disabled="busy" @click="reset">新建会话</el-button>
  <h4>最近会话</h4>
  <button v-for="s in sessions" :key="s.id" class="recent" :disabled="busy" @click="open(s)">设备 #{{s.device}}<br/>{{s.date}}</button>
 </aside>
 <main>
  <div class="bar"><strong>{{current?.equipmentName || '故障排查'}}</strong>
   <el-button v-if="busy" @click="controller?.abort()">中断</el-button>
   <el-button v-else :disabled="!device" @click="send('restore')">恢复会话</el-button>
  </div>
  <div v-if="!result.history?.length" class="intro">选择设备后，描述异常现象、工况和持续时间，也可以查询设备档案、维修历史或库存。</div>
  <div v-for="(item,i) in result.history" :key="i"><p class="input">{{item.input}}</p><p>{{item.outcome}}</p></div>
  <p class="progress">{{phases.join('　/　')}}</p>
  <el-alert v-for="e in result.errors" :key="e" type="warning" :title="e"/>
  <el-alert v-if="problem" type="warning" :title="problem" :closable="false"/>
  <p v-if="result.answer && result.answer !== result.history?.at(-1)?.outcome">{{result.answer}}</p>
  <details v-for="(v,k) in result.results" :key="k"><summary>{{labels[k]}}</summary><pre>{{JSON.stringify(v,null,2)}}</pre></details>
  <article v-if="result.report?.facts">
   <small>{{result.report.mode}}</small>
   <h3>{{result.report.facts}}</h3>
   <h4>可能原因 · 待验证</h4>
   <ul>
    <li v-for="(v,i) in result.report.possible" :key="v">{{v}}
      <small v-if="result.report.evidence_map?.[i]"> 依据 {{result.report.evidence_map[i]?.refs.join('、')}}</small>
    </li>
   </ul>
   <template v-if="result.report.experience?.length">
    <h4>已核验维修经验 · 仅供对照</h4>
    <div v-for="e in result.report.experience" :key="e.order">
      <router-link :to="'/work-orders?id='+e.order">工单 #{{e.order}}</router-link>
      <p>{{e.cause}} · {{e.solution}}</p>
    </div>
   </template>
   <h4>建议核查</h4>
   <ol><li v-for="v in result.report.steps" :key="v">{{v}}</li></ol>
   <p v-for="p in result.report.parts" :key="p.name">{{p.name}} · 可用库存 {{p.stock}}</p>
   <el-alert :title="result.report.risk" type="warning" :closable="false"/>
   <h4>判断依据</h4>
   <details v-for="(s,i) in result.report.sources" :key="s.source+s.chunk">
    <summary>{{i+1}}. {{s.source}} · {{s.version}} · 片段 {{s.chunk+1}}</summary><pre>{{s.text}}</pre>
   </details>
   <el-button v-if="canWrite && result.report.recommend_order && !result.draft" :disabled="busy" type="primary" @click="send('order')">生成工单草稿</el-button>
  </article>
  <router-link v-if="result.results?.create_repair_order" :to="'/work-orders?id='+result.results.create_repair_order.orderId">查看工单 #{{result.results.create_repair_order.orderId}}</router-link>
  <el-button v-if="result.draft" @click="dialog=true">查看待确认草稿</el-button>
  <footer>
   <el-input v-model="message" maxlength="480" :disabled="busy||!!result.draft" type="textarea" :rows="3" placeholder="描述故障，或补充上一轮信息" @keydown.ctrl.enter="send('ask')"/>
   <el-button type="primary" :loading="busy" :disabled="!device || !!result.draft" @click="send('ask')">发送</el-button>
  </footer>
 </main>
 <el-dialog v-model="dialog" title="确认报修内容" width="min(520px,90vw)" :close-on-click-modal="false">
  <template v-if="result.draft">
   <h3>{{result.draft.content.title}} · {{current?.equipmentName}} #{{result.draft.content.device}}</h3>
   <p>{{result.draft.content.description}}</p><p>依据　{{result.draft.content.evidence}}</p>
   <p>草稿 10 分钟内有效。确认后将写入工单并同步设备状态。</p>
  </template>
  <template #footer>
   <el-button :disabled="busy" @click="send('cancel')">取消报修</el-button>
   <el-button :disabled="busy" type="primary" @click="send('confirm')">确认创建</el-button>
  </template>
 </el-dialog>
</section>
</template>

<style scoped>
.diagnosis{display:grid;grid-template-columns:230px minmax(0,1fr);gap:18px;color:#18334c;line-height:1.7}
aside,main{background:white;border:1px solid #dce6ef;border-radius:16px;padding:22px;max-height:76vh;overflow:auto}
.bar,footer{display:flex;align-items:center;justify-content:space-between;gap:14px}
.bar{border-bottom:1px solid #dce6ef;padding-bottom:16px}
.intro{padding:56px 12px;color:#526b82}
.recent{cursor:pointer;border:0;border-bottom:1px solid #eef3f7;background:white;color:#436079;width:100%;text-align:left;padding:12px 0}
.recent:hover,article{background:#f4f8fc}
.input{margin-left:auto;width:fit-content;max-width:90%;padding:10px 16px;background:#e9f3ff;border-radius:12px}
article{padding:20px;margin:18px 0;border-radius:12px}
.progress,small,summary{color:#087c78;font-size:13px}
details{margin:10px 0;cursor:pointer}
pre{white-space:pre-wrap;overflow-wrap:anywhere}
footer{position:sticky;bottom:-22px;background:white;padding:18px 0}
@media(max-width:950px){.diagnosis{grid-template-columns:1fr}aside{max-height:190px}}
</style>
