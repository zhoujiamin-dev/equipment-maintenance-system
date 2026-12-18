<script setup lang="ts">
import {ref,onMounted} from 'vue'
import {ElMessage} from 'element-plus'
import api from '../utils/request'
const devices=ref<{id:number;equipmentName:string}[]>([])
const rows=ref<{name:string;stock:number}[]>([])
const device=ref<number>(), name=ref(''), stock=ref(0)
const admin=localStorage.getItem('role')==='ADMIN'
async function load(){rows.value=(await api.get('/parts/'+device.value)).data.data}
async function save(){
 const res=await api.post('/parts/save',{device:device.value,name:name.value.trim(),stock:stock.value})
 if(res.data.code===200){rows.value=res.data.data;ElMessage.success('库存已更新')}
 else ElMessage.error(res.data.message)
}
onMounted(async()=>{devices.value=(await api.get('/equipment/list')).data.data})
</script>
<template>
<el-card>
 <h2>备件库存</h2>
 <el-form inline>
  <el-form-item label="设备"><el-select v-model="device" style="width:220px" filterable @change="load">
   <el-option v-for="d in devices" :key="d.id" :label="d.equipmentName" :value="d.id"/>
  </el-select></el-form-item>
  <template v-if="admin">
   <el-form-item label="备件"><el-input v-model="name" maxlength="80"/></el-form-item>
   <el-form-item label="库存"><el-input-number v-model="stock" :min="0" :precision="0"/></el-form-item>
   <el-button type="primary" :disabled="!device || !name.trim()" @click="save">新增或更新库存</el-button>
  </template>
 </el-form>
 <el-table :data="rows"><el-table-column prop="name" label="备件"/><el-table-column prop="stock" label="可用数量"/></el-table>
</el-card>
</template>
