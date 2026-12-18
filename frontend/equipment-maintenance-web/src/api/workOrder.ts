import request from '../utils/request'

export function getWorkOrderPage(params: {
  current: number
  size: number
  equipmentId?: number
  status?: string
  title?: string
}) {
  return request.get('/work-order/page', {
    params,
  })
}

export function startWorkOrder(id: number, version: number) {
  return request.put(
    `/work-order/${id}/status`,
    null,
    {
      params: {
        version,
        status: '处理中',
      },
    },
  )
}

export function completeWorkOrder(id: number, result: string, version: number) {
  return request.put(
    `/work-order/${id}/complete`,
    null,
    {
      params: {
        result, version,
      },
    },
  )
}

export function addWorkOrder(key: string, data: {
  equipmentId: number
  title: string
  description?: string
  assignee?: string
}) {
  return request.post(
    '/work-order/add',
    data,
    { headers: { 'Idempotency-Key': key } },
  )
}

export function getWorkOrderHistory(equipmentId: number) {
  return request.get(
    `/work-order/history/${equipmentId}`,
  )
}
