
import { useCallback, useEffect, useState } from 'react';

import {
  Plus, Pencil, Trash2, NotebookPen,
  RefreshCw, X
} from 'lucide-react';

import {
  listNotes,
  createNote,
  updateNote,
  deleteNote,
  getErrorMessage
} from '../api';

import {
  MarkdownContent,
  Sources,
  inputClass,
  buttonClass
} from './ResearchResult';

export default function Notes({ workspaceId }) {
  const [notes, setNotes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const [editing, setEditing] = useState(null);
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');

  const refresh = useCallback(async () => {
    setLoading(true);
    setError('');

    try {
      const response = await listNotes(workspaceId);
      setNotes(response.notes || []);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  function startNew() {
    setEditing('new');
    setTitle('');
    setContent('');
    setError('');
  }

  function startEdit(note) {
    setEditing(note.id);
    setTitle(note.title);
    setContent(note.content);
    setError('');
  }

  function cancel() {
    setEditing(null);
    setTitle('');
    setContent('');
  }

  async function save(event) {
    event.preventDefault();

    if (!title.trim() || !content.trim() || busy) return;

    setBusy(true);
    setError('');

    try {
      const payload = {
        title: title.trim(),
        content: content.trim()
      };

      if (editing === 'new') {
        await createNote(workspaceId, {
          ...payload,
          note_type: 'manual',
          sources: []
        });
      } else {
        await updateNote(
          workspaceId,
          editing,
          payload
        );
      }

      cancel();
      await refresh();

    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(note) {
    if (!window.confirm(`Delete "${note.title}"?`)) return;

    setBusy(true);
    setError('');

    try {
      await deleteNote(workspaceId, note.id);

      if (editing === note.id) cancel();

      await refresh();

    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex-1 min-h-0 overflow-y-auto p-6">

      <div className="max-w-5xl mx-auto">

        <div className="flex items-center justify-between gap-4 flex-wrap mb-6">

          <div>
            <h2 className="text-2xl font-bold text-white">
              Research notebook
            </h2>

            <p className="text-sm text-slate-400 mt-2">
              {notes.length} saved research notes
            </p>
          </div>

          <div className="flex gap-3">

            <button
              onClick={refresh}
              disabled={loading || busy}
              className="border border-slate-700 rounded-lg p-3 text-slate-400 hover:text-white"
              title="Refresh notes"
            >
              <RefreshCw
                size={17}
                className={loading ? 'animate-spin' : ''}
              />
            </button>

            <button
              onClick={startNew}
              disabled={busy}
              className={`${buttonClass} flex items-center gap-2`}
            >
              <Plus size={17} />
              New note
            </button>

          </div>
        </div>

        {error && (
          <div className="bg-red-500/10 text-red-400 rounded-lg p-4 mb-5 text-sm">
            {error}
          </div>
        )}

        {editing !== null && (
          <form
            onSubmit={save}
            className="bg-slate-900 border border-indigo-500/30 rounded-xl p-6 mb-6 space-y-4"
          >

            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-white">
                {editing === 'new' ? 'New research note' : 'Edit note'}
              </h3>

              <button
                type="button"
                onClick={cancel}
                disabled={busy}
                className="text-slate-400 hover:text-white"
              >
                <X size={18} />
              </button>
            </div>

            <input
              value={title}
              onChange={event => setTitle(event.target.value)}
              maxLength={255}
              placeholder="Note title"
              className={inputClass}
              required
            />

            <textarea
              value={content}
              onChange={event => setContent(event.target.value)}
              maxLength={200000}
              rows={10}
              placeholder="Write your research findings here. Markdown is supported."
              className={inputClass}
              required
            />

            <div className="flex gap-3">
              <button
                type="submit"
                disabled={busy || !title.trim() || !content.trim()}
                className={buttonClass}
              >
                {busy ? 'Saving...' : 'Save note'}
              </button>

              <button
                type="button"
                onClick={cancel}
                disabled={busy}
                className="text-slate-400 px-4"
              >
                Cancel
              </button>
            </div>

          </form>
        )}

        {loading ? (
          <p className="text-slate-400">Loading notes...</p>

        ) : notes.length === 0 ? (
          <div className="text-center py-20 text-slate-500">
            <NotebookPen size={48} className="mx-auto mb-4" />

            <h3 className="text-lg text-slate-300">
              Your notebook is empty
            </h3>

            <p className="text-sm mt-2">
              Save an AI answer or create your first research note.
            </p>
          </div>

        ) : (
          <div className="space-y-5">

            {notes.map(note => (
              <article
                key={note.id}
                className="bg-slate-900 border border-slate-800 rounded-xl p-6"
              >

                <div className="flex items-start justify-between gap-4 mb-5">

                  <div className="min-w-0">

                    <span className="inline-block text-xs uppercase text-indigo-300 bg-indigo-500/10 px-2 py-1 rounded mb-2">
                      {note.note_type}
                    </span>

                    <h3 className="text-lg font-semibold text-white break-words">
                      {note.title}
                    </h3>

                    <p className="text-xs text-slate-500 mt-2">
                      {new Date(note.updated_at || note.created_at).toLocaleString()}
                    </p>

                  </div>

                  <div className="flex gap-3">

                    <button
                      onClick={() => startEdit(note)}
                      disabled={busy}
                      title="Edit note"
                      className="text-slate-400 hover:text-indigo-300"
                    >
                      <Pencil size={17} />
                    </button>

                    <button
                      onClick={() => remove(note)}
                      disabled={busy}
                      title="Delete note"
                      className="text-slate-400 hover:text-red-400"
                    >
                      <Trash2 size={17} />
                    </button>

                  </div>
                </div>

                <MarkdownContent content={note.content} />

                <Sources sources={note.sources || []} />

              </article>
            ))}

          </div>
        )}

      </div>
    </div>
  );
}
