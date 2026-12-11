
import { useRef, useState } from 'react';

import {
  Database, Folder, Plus, Upload,
  FileText, Trash2, LogOut, CheckCircle2,
  LoaderCircle, AlertCircle, Pencil
} from 'lucide-react';

import {
  createWorkspace,
  updateWorkspace,
  deleteWorkspace,
  uploadDocument,
  deleteDocument,
  getErrorMessage
} from '../api';

export default function Sidebar({
  email,
  workspaces,
  activeWorkspace,
  documents,
  selectedIds,
  onSelectWorkspace,
  onWorkspacesChanged,
  onDocumentsChanged,
  onToggleDocument,
  onLogout
}) {
  const fileInput = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function execute(action) {
    setError('');
    setBusy(true);

    try {
      await action();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function handleCreate() {
    const name = window.prompt('Workspace name:');

    if (!name?.trim()) return;

    execute(async () => {
      await createWorkspace(name.trim());
      await onWorkspacesChanged();
    });
  }

  function handleRename(workspace) {
    const name = window.prompt(
      'Rename workspace:',
      workspace.name
    );

    if (!name?.trim()) return;

    execute(async () => {
      await updateWorkspace(workspace.id, name.trim());
      await onWorkspacesChanged();
    });
  }

  function handleDeleteWorkspace(workspace) {
    if (!window.confirm(
      `Delete "${workspace.name}" and all its documents and notes?`
    )) return;

    execute(async () => {
      await deleteWorkspace(workspace.id);
      await onWorkspacesChanged();
    });
  }

  function handleUpload(e) {
    const files = Array.from(e.target.files || []);
    const workspaceId = activeWorkspace?.id;

    e.target.value = '';

    if (!workspaceId || !files.length) return;

    execute(async () => {
      try {
        for (const file of files) {
          await uploadDocument(workspaceId, file);
        }
      } finally {
        await onDocumentsChanged(workspaceId);
      }
    });
  }

  function handleDeleteDocument(document) {
    if (!window.confirm(
      `Delete "${document.filename}"?`
    )) return;

    const workspaceId = activeWorkspace.id;

    execute(async () => {
      await deleteDocument(workspaceId, document.id);
      await onDocumentsChanged(workspaceId);
    });
  }

  return (
    <aside className="w-full md:w-72 md:shrink-0 bg-slate-900 border-r border-slate-800 flex flex-col md:h-screen">

      <div className="p-5 border-b border-slate-800">
        <div className="flex items-center gap-3">
          <Database size={25} className="text-indigo-400" />
          <div>
            <h1 className="font-bold text-white">RAG Research</h1>
            <p className="text-xs text-slate-500">
              Research intelligence platform
            </p>
          </div>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4">

        <div className="flex items-center justify-between mb-3">
          <span className="text-xs font-semibold tracking-wider text-slate-500">
            WORKSPACES
          </span>

          <button
            disabled={busy}
            onClick={handleCreate}
            title="Create workspace"
            className="p-1.5 rounded hover:bg-slate-800 text-indigo-400"
          >
            <Plus size={18} />
          </button>
        </div>

        <div className="space-y-1">
          {workspaces.map(workspace => (
            <div
              key={workspace.id}
              className={`group flex items-center gap-1 rounded-lg ${
                activeWorkspace?.id === workspace.id
                  ? 'bg-indigo-500/15 text-indigo-300'
                  : 'hover:bg-slate-800 text-slate-400'
              }`}
            >
              <button
                disabled={busy}
                onClick={() => onSelectWorkspace(workspace.id)}
                className="flex items-center gap-2 flex-1 min-w-0 p-3 text-left"
              >
                <Folder size={17} className="shrink-0" />
                <span className="truncate text-sm">
                  {workspace.name}
                </span>
              </button>

              <button
                disabled={busy}
                onClick={() => handleRename(workspace)}
                title="Rename workspace"
                className="p-1.5 hover:text-white"
              >
                <Pencil size={13} />
              </button>

              <button
                disabled={busy}
                onClick={() => handleDeleteWorkspace(workspace)}
                title="Delete workspace"
                className="p-1.5 mr-1 hover:text-red-400"
              >
                <Trash2 size={14} />
              </button>
            </div>
          ))}

          {!workspaces.length && (
            <p className="text-sm text-slate-500 p-2">
              Create a workspace to get started.
            </p>
          )}
        </div>

        {activeWorkspace && (
          <>
            <div className="border-t border-slate-800 my-5" />

            <div className="flex justify-between items-center mb-3">
              <span className="text-xs font-semibold tracking-wider text-slate-500">
                DOCUMENTS
              </span>

              <span className="text-xs text-slate-500">
                {documents.length}
              </span>
            </div>

            <input
              ref={fileInput}
              type="file"
              accept=".pdf,application/pdf"
              multiple
              hidden
              onChange={handleUpload}
            />

            <button
              disabled={busy}
              onClick={() => fileInput.current?.click()}
              className="w-full flex items-center justify-center gap-2 border border-dashed border-indigo-500/40 bg-indigo-500/5 hover:bg-indigo-500/10 text-indigo-300 rounded-lg py-3 text-sm mb-4"
            >
              <Upload size={16} />
              Upload PDFs
            </button>

            <p className="text-xs text-slate-500 mb-3">
              Select ready documents to restrict research.
            </p>

            <div className="space-y-2">
              {documents.map(document => (
                <div
                  key={document.id}
                  className="bg-slate-950/60 border border-slate-800 rounded-lg p-3"
                >
                  <div className="flex items-center gap-2">

                    <input
                      type="checkbox"
                      checked={selectedIds.includes(document.id)}
                      disabled={document.status !== 'ready'}
                      onChange={() => onToggleDocument(document.id)}
                      className="accent-indigo-500"
                    />

                    <FileText size={16} className="text-slate-400 shrink-0" />

                    <span
                      title={document.filename}
                      className="text-xs truncate flex-1"
                    >
                      {document.filename}
                    </span>

                    <button
                      disabled={
                        busy ||
                        !['ready', 'failed'].includes(document.status)
                      }
                      onClick={() => handleDeleteDocument(document)}
                      title="Delete document"
                      className="text-slate-500 hover:text-red-400"
                    >
                      <Trash2 size={14} />
                    </button>

                  </div>

                  <div className="flex items-center gap-1.5 mt-2 ml-6 text-xs">

                    {document.status === 'ready' ? (
                      <CheckCircle2 size={12} className="text-emerald-400" />
                    ) : document.status === 'failed' ? (
                      <AlertCircle size={12} className="text-red-400" />
                    ) : (
                      <LoaderCircle size={12} className="animate-spin text-amber-400" />
                    )}

                    <span className={
                      document.status === 'ready'
                        ? 'text-emerald-400'
                        : document.status === 'failed'
                        ? 'text-red-400'
                        : 'text-amber-400'
                    }>
                      {document.status}
                    </span>

                  </div>
                </div>
              ))}
            </div>
          </>
        )}

        {busy && (
          <div className="flex items-center gap-2 mt-4 text-xs text-indigo-400">
            <LoaderCircle size={14} className="animate-spin" />
            Processing request...
          </div>
        )}

        {error && (
          <div className="mt-4 text-xs text-red-400 bg-red-500/10 p-3 rounded-lg break-words">
            {error}
          </div>
        )}

      </div>

      <div className="border-t border-slate-800 p-4">
        <p className="text-xs text-slate-400 truncate mb-3">
          {email}
        </p>

        <button
          onClick={onLogout}
          className="flex items-center gap-2 text-sm text-slate-400 hover:text-white"
        >
          <LogOut size={16} />
          Sign out
        </button>
      </div>

    </aside>
  );
}
