
import axios from 'axios';

const api = axios.create({
  baseURL:
    import.meta.env.VITE_API_URL ||
    'http://127.0.0.1:8000',
  timeout: 120000,
});

let accessToken = null;

// ---------- Authentication ----------

export function setAccessToken(token) {
  accessToken = token;
}

export function clearAccessToken() {
  accessToken = null;
}

// Automatically attach JWT to protected requests.

api.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers.Authorization =
      `Bearer ${accessToken}`;
  }

  return config;
});

// Handle expired or invalid authentication.

api.interceptors.response.use(
  (response) => response,

  (error) => {
    if (
      error.response?.status === 401 &&
      accessToken
    ) {
      clearAccessToken();

      window.dispatchEvent(
        new Event('auth-expired')
      );
    }

    return Promise.reject(error);
  }
);

// ---------- Error Handling ----------

export function getErrorMessage(error) {
  const detail = error.response?.data?.detail;

  if (typeof detail === 'string') {
    return detail;
  }

  if (Array.isArray(detail)) {
    return detail
      .map((item) => item.msg)
      .join(', ');
  }

  if (detail?.message) {
    return detail.message;
  }

  return error.message || 'Something went wrong';
}

// ---------- Users ----------

export async function register(email, password) {
  const response = await api.post('/register', {
    email,
    password,
  });

  return response.data;
}

export async function login(email, password) {
  const response = await api.post('/login', {
    email,
    password,
  });

  setAccessToken(response.data.access_token);

  return response.data;
}

// ---------- Workspaces ----------

export async function listWorkspaces() {
  const response = await api.get('/workspaces');
  return response.data;
}

export async function createWorkspace(name) {
  const response = await api.post('/workspaces', {
    name,
  });

  return response.data;
}

export async function getWorkspace(workspaceId) {
  const response = await api.get(
    `/workspaces/${workspaceId}`
  );

  return response.data;
}

export async function updateWorkspace(
  workspaceId,
  name
) {
  const response = await api.put(
    `/workspaces/${workspaceId}`,
    { name }
  );

  return response.data;
}

export async function deleteWorkspace(workspaceId) {
  const response = await api.delete(
    `/workspaces/${workspaceId}`
  );

  return response.data;
}

// ---------- Documents ----------

export async function listDocuments(workspaceId) {
  const response = await api.get(
    `/workspaces/${workspaceId}/documents`
  );

  return {
    ...response.data,
    documents: response.data.documents.map(doc => ({
      ...doc,
      id: doc.document_id
    }))
  };
}

export async function uploadDocument(
  workspaceId,
  file
) {
  const formData = new FormData();

  formData.append('file', file);

  const response = await api.post(
    `/workspaces/${workspaceId}/documents`,
    formData
  );

  return response.data;
}

export async function deleteDocument(
  workspaceId,
  documentId
) {
  const response = await api.delete(
    `/workspaces/${workspaceId}/documents/${documentId}`
  );

  return response.data;
}

// ---------- RAG Query ----------

export async function queryDocuments(
  workspaceId,
  question,
  documentIds = null,
  topK = 5,
  maxDistance = null
) {
  const response = await api.post(
    `/workspaces/${workspaceId}/query`,
    {
      question,
      top_k: topK,
      document_ids:
        documentIds?.length ? documentIds : null,
      max_distance: maxDistance,
    }
  );

  return response.data;
}

// ---------- Summary ----------

export async function summarizeDocument(
  workspaceId,
  documentId
) {
  const response = await api.post(
    `/workspaces/${workspaceId}/summarize`,
    {
      document_id: documentId,
    }
  );

  return response.data;
}

// ---------- Comparison ----------

export async function compareDocuments(
  workspaceId,
  documentIds,
  focus = null
) {
  const response = await api.post(
    `/workspaces/${workspaceId}/compare`,
    {
      document_ids: documentIds,
      focus: focus || null,
    }
  );

  return response.data;
}

// ---------- Research Notes ----------

export async function listNotes(workspaceId) {
  const response = await api.get(
    `/workspaces/${workspaceId}/notes`
  );

  return response.data;
}

export async function getNote(
  workspaceId,
  noteId
) {
  const response = await api.get(
    `/workspaces/${workspaceId}/notes/${noteId}`
  );

  return response.data;
}

export async function createNote(
  workspaceId,
  note
) {
  const response = await api.post(
    `/workspaces/${workspaceId}/notes`,
    note
  );

  return response.data;
}

export async function updateNote(
  workspaceId,
  noteId,
  updates
) {
  const response = await api.patch(
    `/workspaces/${workspaceId}/notes/${noteId}`,
    updates
  );

  return response.data;
}

export async function deleteNote(
  workspaceId,
  noteId
) {
  const response = await api.delete(
    `/workspaces/${workspaceId}/notes/${noteId}`
  );

  return response.data;
}

// ---------- Research Reports ----------

export async function generateReport(
  workspaceId,
  documentIds,
  objective
) {
  const response = await api.post(
    `/workspaces/${workspaceId}/report`,
    {
      document_ids: documentIds,
      objective,
    }
  );

  return response.data;
}

// ---------- Visualizations ----------

export async function generateVisualization(
  workspaceId,
  documentIds,
  objective,
  chartType = 'auto'
) {
  const response = await api.post(
    `/workspaces/${workspaceId}/visualize`,
    {
      document_ids: documentIds,
      objective,
      chart_type: chartType,
    }
  );

  return response.data;
}

// ---------- Health Checks ----------

export async function checkSystemHealth() {
  const services = ['redis', 'kafka'];

  const results = await Promise.allSettled(
    services.map((service) =>
      api.get(`/health/${service}`)
    )
  );

  return Object.fromEntries(
    services.map((service, index) => [
      service,
      results[index].status === 'fulfilled',
    ])
  );
}

export default api;
