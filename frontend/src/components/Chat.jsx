
import { useEffect, useRef, useState } from 'react';

import {
  Send, Bot, UserRound, LoaderCircle,
  BookOpen, SlidersHorizontal, Sparkles,
  Bookmark, AlertCircle
} from 'lucide-react';

import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

import {
  queryDocuments,
  createNote,
  getErrorMessage
} from '../api';

export default function Chat({
  workspaceId,
  documents,
  selectedIds
}) {
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [advanced, setAdvanced] = useState(false);
  const [topK, setTopK] = useState(5);
  const [maxDistance, setMaxDistance] = useState('');
  const [saved, setSaved] = useState([]);
  const [saving, setSaving] = useState(null);

  const bottomRef = useRef(null);

  const readyCount = documents.filter(
    doc => doc.status === 'ready'
  ).length;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      behavior: 'smooth'
    });
  }, [messages, busy]);

  async function handleSubmit(e) {
    e.preventDefault();

    const text = question.trim();

    if (!text || busy || !readyCount) return;

    setMessages(previous => [
      ...previous,
      {
        id: crypto.randomUUID(),
        role: 'user',
        content: text
      }
    ]);

    setQuestion('');
    setError('');
    setBusy(true);

    try {
      const result = await queryDocuments(
        workspaceId,
        text,
        selectedIds.length ? selectedIds : null,
        topK,
        maxDistance === '' ? null : Number(maxDistance)
      );

      const answer = result.answer ?? result.response;

      if (typeof answer !== 'string') {
        throw new Error(
          'Unexpected answer format from backend.'
        );
      }

      setMessages(previous => [
        ...previous,
        {
          id: crypto.randomUUID(),
          role: 'assistant',
          content: answer,
          sources: Array.isArray(result.sources)
            ? result.sources
            : [],
          question: text
        }
      ]);

    } catch (err) {
      setError(getErrorMessage(err));
      setQuestion(text);
    } finally {
      setBusy(false);
    }
  }

  async function saveAnswer(message) {
    setError('');
    setSaving(message.id);

    try {
      const sources = (message.sources || [])
        .filter(source =>
          Number(source.document_id) > 0 &&
          source.filename &&
          Number(source.page) > 0
        )
        .map(source => ({
          document_id: Number(source.document_id),
          filename: source.filename,
          page: Number(source.page),
          source_number: source.source_number || null,
          chunk_id: source.chunk_id || null
        }));

      await createNote(workspaceId, {
        title: message.question.slice(0, 255),
        content: message.content,
        note_type: 'answer',
        sources
      });

      setSaved(previous => [...previous, message.id]);

    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(null);
    }
  }

  return (
    <div className="flex flex-col flex-1 min-h-0">

      <div className="flex-1 overflow-y-auto p-5 md:p-8">

        <div className="max-w-4xl mx-auto space-y-6">

          {!messages.length && (
            <div className="text-center py-20">

              <div className="inline-flex p-5 rounded-2xl bg-indigo-500/10 mb-5">
                <Sparkles size={36} className="text-indigo-400" />
              </div>

              <h2 className="text-2xl font-bold text-white">
                Explore your knowledge
              </h2>

              <p className="text-slate-400 mt-3 max-w-lg mx-auto">
                Ask questions across your documents and
                receive AI-generated answers with source citations.
              </p>

              <div className="flex flex-wrap justify-center gap-2 mt-7">
                {[
                  'What are the key findings?',
                  'Summarize the main concepts.',
                  'What conclusions can be drawn?'
                ].map(prompt => (
                  <button
                    key={prompt}
                    onClick={() => setQuestion(prompt)}
                    className="text-sm border border-slate-700 hover:border-indigo-500/50 bg-slate-900 rounded-lg px-4 py-3 text-slate-300"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map(message => (
            <div
              key={message.id}
              className={`flex gap-3 ${
                message.role === 'user'
                  ? 'justify-end'
                  : 'justify-start'
              }`}
            >

              {message.role === 'assistant' && (
                <div className="w-9 h-9 rounded-xl bg-indigo-500/15 flex items-center justify-center shrink-0">
                  <Bot size={20} className="text-indigo-400" />
                </div>
              )}

              <div className={`rounded-2xl p-5 max-w-[88%] min-w-0 ${
                message.role === 'user'
                  ? 'bg-indigo-600/20 border border-indigo-500/20'
                  : 'bg-slate-900 border border-slate-800 flex-1'
              }`}>

                {message.role === 'assistant' ? (
                  <>
                    <p className="text-xs font-semibold text-indigo-400 mb-4">
                      RESEARCH ASSISTANT
                    </p>

                    <div className="markdown-body">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>
                        {message.content}
                      </ReactMarkdown>
                    </div>

                    {!!message.sources.length && (
                      <div className="border-t border-slate-800 mt-5 pt-4">

                        <div className="flex items-center gap-2 text-xs text-slate-400 mb-3">
                          <BookOpen size={14} />
                          SOURCES
                        </div>

                        <div className="flex flex-wrap gap-2">
                          {message.sources.map((source, index) => (
                            <div
                              key={index}
                              className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs"
                            >
                              <p className="text-indigo-300">
                                [{source.source_number ?? index + 1}]
                                {' '}
                                {source.filename || 'Document'}
                              </p>

                              <p className="text-slate-500 mt-1">
                                Page {source.page ?? '—'}
                              </p>
                            </div>
                          ))}
                        </div>

                      </div>
                    )}

                    <button
                      disabled={
                        saved.includes(message.id) ||
                        saving !== null
                      }
                      onClick={() => saveAnswer(message)}
                      className="flex items-center gap-2 mt-5 text-xs text-slate-400 hover:text-indigo-300"
                    >
                      <Bookmark size={15} />
                      {saved.includes(message.id)
                        ? 'Saved to notebook'
                        : saving === message.id
                        ? 'Saving...'
                        : 'Save to notebook'}
                    </button>
                  </>
                ) : (
                  <p className="text-sm whitespace-pre-wrap break-words">
                    {message.content}
                  </p>
                )}

              </div>

              {message.role === 'user' && (
                <div className="w-9 h-9 rounded-xl bg-slate-800 flex items-center justify-center shrink-0">
                  <UserRound size={18} />
                </div>
              )}

            </div>
          ))}

          {busy && (
            <div className="flex items-center gap-3 text-slate-400 text-sm">
              <LoaderCircle size={20} className="animate-spin text-indigo-400" />
              Retrieving relevant evidence and generating answer...
            </div>
          )}

          <div ref={bottomRef} />

        </div>
      </div>

      <div className="border-t border-slate-800 p-4 md:p-6">

        <div className="max-w-4xl mx-auto">

          {error && (
            <div className="flex items-center gap-2 text-red-400 text-sm bg-red-500/10 rounded-lg p-3 mb-3">
              <AlertCircle size={17} className="shrink-0" />
              {error}
            </div>
          )}

          <div className="flex justify-between items-center mb-3 text-xs">

            <span className="text-slate-400">
              {selectedIds.length
                ? `${selectedIds.length} selected documents`
                : `All ${readyCount} ready documents`}
            </span>

            <button
              onClick={() => setAdvanced(!advanced)}
              className="flex items-center gap-2 text-slate-400 hover:text-white"
            >
              <SlidersHorizontal size={14} />
              Retrieval settings
            </button>

          </div>

          {advanced && (
            <div className="flex flex-wrap gap-4 bg-slate-900 border border-slate-800 rounded-lg p-4 mb-3">

              <label className="text-xs text-slate-400">
                Top K
                <input
                  type="number"
                  min="1"
                  max="20"
                  value={topK}
                  onChange={e => setTopK(Number(e.target.value))}
                  className="block mt-2 w-24 bg-slate-950 border border-slate-700 rounded p-2"
                />
              </label>

              <label className="text-xs text-slate-400">
                Maximum distance (optional)
                <input
                  type="number"
                  min="0"
                  max="2"
                  step="0.05"
                  value={maxDistance}
                  onChange={e => setMaxDistance(e.target.value)}
                  placeholder="Automatic"
                  className="block mt-2 w-40 bg-slate-950 border border-slate-700 rounded p-2"
                />
              </label>

            </div>
          )}

          <form
            onSubmit={handleSubmit}
            className="flex gap-3 bg-slate-900 border border-slate-700 focus-within:border-indigo-500 rounded-xl p-3"
          >
            <input
              value={question}
              onChange={e => setQuestion(e.target.value)}
              placeholder={
                readyCount
                  ? 'Ask your documents anything...'
                  : 'Upload a PDF and wait for ingestion...'
              }
              disabled={busy || !readyCount}
              className="flex-1 min-w-0 bg-transparent outline-none px-2 text-sm"
            />

            <button
              disabled={
                busy ||
                !question.trim() ||
                !readyCount ||
                !Number.isInteger(topK) ||
                topK < 1 ||
                topK > 20 ||
                (maxDistance !== '' &&
                  (Number(maxDistance) < 0 ||
                   Number(maxDistance) > 2))
              }
              className="bg-indigo-600 hover:bg-indigo-500 rounded-lg p-3"
            >
              <Send size={18} />
            </button>
          </form>

          <p className="text-center text-xs text-slate-600 mt-3">
            AI-generated research. Always verify cited evidence.
          </p>

        </div>
      </div>

    </div>
  );
}
