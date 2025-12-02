import axios from 'axios'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

const client = axios.create({
  baseURL: BASE_URL,
})

function setToken(token) {
  if (token) {
    client.defaults.headers.common.Authorization = `Bearer ${token}`
  } else {
    delete client.defaults.headers.common.Authorization
  }
}

async function login({ username, password }) {
  const { data } = await client.post('/login', { username, password })
  return data
}

async function getMe() {
  const { data } = await client.get('/me')
  return data
}

async function uploadFile(file) {
  const formData = new FormData()
  formData.append('file', file)
  const { data } = await client.post('/upload-pdf', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

async function listFiles() {
  const { data } = await client.get('/files')
  return data
}

async function query({ file_id, query, conversation_id, message_history, show_similarity, show_query_embedding }) {
  const { data } = await client.post(
    `/query?show_similarity=${show_similarity ? 'true' : 'false'}&show_query_embedding=${show_query_embedding ? 'true' : 'false'}`,
    {
      file_id,
      query,
      conversation_id,
      message_history,
    },
  )
  return data
}

async function listConversations() {
  const { data } = await client.get('/conversations')
  return data
}

async function getConversation(conversation_id) {
  const { data } = await client.get(`/conversations/${conversation_id}`)
  return data
}

export const api = {
  client,
  setToken,
  login,
  getMe,
  uploadFile,
  listFiles,
  query,
  listConversations,
  getConversation,
}


