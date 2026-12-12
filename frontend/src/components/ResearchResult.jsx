
import { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Bookmark, LoaderCircle, BookOpen } from 'lucide-react';

import {
  ResponsiveContainer, BarChart, Bar,
  LineChart, Line, PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend
} from 'recharts';

import {
  summarizeDocument,
  compareDocuments,
  generateReport,
  generateVisualization,
  createNote,
  getErrorMessage
} from '../api';

export const inputClass =
  'w-full bg-slate-950 border border-slate-700 rounded-lg px-4 py-3 text-sm text-slate-200 focus:outline-none focus:border-indigo-500';

export const buttonClass =
  'bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 disabled:cursor-not-allowed text-white px-5 py-3 rounded-lg text-sm font-medium transition';

export function MarkdownContent({ content }) {
  return (
    <div className="markdown-content leading-relaxed break-words">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>
        {content || ''}
      </ReactMarkdown>
    </div>
  );
}

export function Sources({ sources = [] }) {
  if (!sources.length) return null;

  return (
    <div className="mt-6 pt-5 border-t border-slate-800">
      <div className="flex items-center gap-2 text-xs text-slate-400 uppercase mb-3">
        <BookOpen size={16} />
        Sources
      </div>

      <div className="flex flex-wrap gap-2">
        {sources.map((source, index) => (
          <div
            key={`${source.chunk_id || source.document_id}-${index}`}
            className="bg-slate-950 border border-slate-800 rounded-lg px-4 py-3 text-sm"
          >
            <div className="text-indigo-300 break-all">
              [{source.source_number ?? index + 1}] {source.filename}
            </div>

            <div className="text-slate-500 mt-1">
              Page {source.page}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function ResearchResult({
  workspaceId,
  title,
  content,
  sources = [],
  noteType,
  children
}) {
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');

  async function saveResult() {
    setSaving(true);
    setError('');

    try {
      await createNote(workspaceId, {
        title: title.slice(0, 255),
        content,
        note_type: noteType,
        sources: sources.map(source => ({
          document_id: source.document_id,
          filename: source.filename,
          page: source.page,
          source_number: source.source_number ?? null,
          chunk_id: source.chunk_id ?? null
        }))
      });

      setSaved(true);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="bg-slate-900 border border-slate-800 rounded-xl p-6 mt-6">

      <h3 className="text-xs font-semibold text-indigo-400 uppercase tracking-wide mb-5">
        {title}
      </h3>

      {children}

      <MarkdownContent content={content} />

      <Sources sources={sources} />

      {noteType && content && (
        <button
          onClick={saveResult}
          disabled={saving || saved}
          className="flex items-center gap-2 text-sm text-slate-400 hover:text-indigo-300 disabled:opacity-50 mt-6"
        >
          <Bookmark size={16} />
          {saved
            ? 'Saved to notebook'
            : saving
              ? 'Saving...'
              : 'Save to notebook'}
        </button>
      )}

      {error && (
        <p className="text-red-400 text-sm mt-3">{error}</p>
      )}

    </section>
  );
}

const chartColors = [
  '#818cf8', '#34d399', '#38bdf8',
  '#fbbf24', '#f472b6', '#a78bfa'
];

function Visualization({ visualization: v }) {
  if (!v) return null;

  if (v.status !== 'success' || !v.data?.length) {
    return (
      <div className="bg-amber-500/10 border border-amber-500/20 rounded-lg p-4 text-amber-300 text-sm mb-5">
        Insufficient quantitative evidence to generate a chart.
      </div>
    );
  }

  const tooltipStyle = {
    backgroundColor: '#0f172a',
    border: '1px solid #334155',
    borderRadius: '8px',
    color: '#e2e8f0'
  };

  return (
    <div className="mb-6">

      <h3 className="text-xl font-semibold text-white mb-2">
        {v.title}
      </h3>

      <p className="text-sm text-slate-400 mb-5">
        {v.x_label} / {v.y_label}
        {v.unit ? ` (${v.unit})` : ''}
      </p>

      <div className="h-80 w-full min-w-0">
        <ResponsiveContainer width="100%" height="100%">

          {v.chart_type === 'pie' ? (
            <PieChart>
              <Pie
                data={v.data}
                dataKey="value"
                nameKey="label"
                outerRadius={105}
                label
              >
                {v.data.map((point, index) => (
                  <Cell
                    key={index}
                    fill={chartColors[index % chartColors.length]}
                  />
                ))}
              </Pie>

              <Tooltip contentStyle={tooltipStyle} />
              <Legend />
            </PieChart>

          ) : v.chart_type === 'line' ? (
            <LineChart data={v.data}>
              <CartesianGrid stroke="#334155" strokeDasharray="3 3" />
              <XAxis dataKey="label" stroke="#94a3b8" />
              <YAxis stroke="#94a3b8" />
              <Tooltip contentStyle={tooltipStyle} />
              <Line
                type="linear"
                dataKey="value"
                stroke="#818cf8"
                strokeWidth={3}
              />
            </LineChart>

          ) : (
            <BarChart data={v.data}>
              <CartesianGrid stroke="#334155" strokeDasharray="3 3" />
              <XAxis dataKey="label" stroke="#94a3b8" />
              <YAxis stroke="#94a3b8" />
              <Tooltip contentStyle={tooltipStyle} />
              <Bar
                dataKey="value"
                fill="#818cf8"
                radius={[5, 5, 0, 0]}
              />
            </BarChart>
          )}

        </ResponsiveContainer>
      </div>

      <div className="overflow-x-auto mt-5">
        <table className="w-full text-sm text-left">
          <thead className="text-slate-400 border-b border-slate-700">
            <tr>
              <th className="p-3">Label</th>
              <th className="p-3">Value</th>
              <th className="p-3">Sources</th>
            </tr>
          </thead>

          <tbody>
            {v.data.map((point, index) => (
              <tr key={index} className="border-b border-slate-800">
                <td className="p-3">{point.label}</td>
                <td className="p-3">
                  {point.value} {v.unit}
                </td>
                <td className="p-3 text-indigo-300">
                  {point.source_numbers?.join(', ')}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

    </div>
  );
}

const configurations = {
  summary: {
    title: 'Document summarization',
    description: 'Extract key topics and findings from a document.',
    action: 'Generate summary',
    min: 1,
    max: 1
  },
  comparison: {
    title: 'Document comparison',
    description: 'Compare findings across multiple documents.',
    action: 'Compare documents',
    min: 2,
    max: 5
  },
  report: {
    title: 'Research reports',
    description: 'Generate a structured report based on your objective.',
    action: 'Generate report',
    min: 1,
    max: 5
  },
  visualization: {
    title: 'Data visualization',
    description: 'Extract and visualize quantitative evidence.',
    action: 'Generate chart',
    min: 1,
    max: 5
  }
};

export function ResearchTool({
  mode,
  workspaceId,
  documents = [],
  selectedIds = []
}) {
  const config = configurations[mode];

  const readyDocuments = documents.filter(
    doc => doc.status === 'ready'
  );

  const [ids, setIds] = useState(() =>
    selectedIds.slice(0, config.max)
  );

  const [objective, setObjective] = useState('');
  const [chartType, setChartType] = useState('auto');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);

  const validIds = ids.filter(id =>
    readyDocuments.some(doc => doc.id === id)
  );

  const needsObjective =
    mode === 'report' || mode === 'visualization';

  const canSubmit =
    validIds.length >= config.min &&
    validIds.length <= config.max &&
    (!needsObjective || objective.trim().length > 0);

  function toggle(id) {
    setIds(previous => {
      if (previous.includes(id)) {
        return previous.filter(item => item !== id);
      }

      if (config.max === 1) return [id];

      const current = previous.filter(item =>
        readyDocuments.some(doc => doc.id === item)
      );

      if (current.length >= config.max) return current;

      return [...current, id];
    });
  }

  async function submit(event) {
    event.preventDefault();

    if (!canSubmit || loading) return;

    setLoading(true);
    setError('');
    setResult(null);

    try {
      let response;

      if (mode === 'summary') {
        response = await summarizeDocument(
          workspaceId, validIds[0]
        );
      } else if (mode === 'comparison') {
        response = await compareDocuments(
          workspaceId, validIds, objective.trim()
        );
      } else if (mode === 'report') {
        response = await generateReport(
          workspaceId, validIds, objective.trim()
        );
      } else {
        response = await generateVisualization(
          workspaceId, validIds,
          objective.trim(), chartType
        );
      }

      setResult(response);
      setRevision(previous => previous + 1);

    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex-1 min-h-0 overflow-y-auto p-6">

      <div className="max-w-5xl mx-auto">

        <h2 className="text-2xl font-bold text-white">
          {config.title}
        </h2>

        <p className="text-slate-400 text-sm mt-2 mb-6">
          {config.description}
        </p>

        <form
          onSubmit={submit}
          className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-5"
        >

          <div className="flex justify-between items-center">
            <label className="text-sm font-medium">
              Select documents
            </label>

            <span className="text-xs text-slate-500">
              {validIds.length} / {config.max} selected
            </span>
          </div>

          <div className="space-y-2 max-h-60 overflow-y-auto">

            {!readyDocuments.length && (
              <p className="text-slate-500 text-sm">
                Upload a PDF and wait for ingestion to finish.
              </p>
            )}

            {readyDocuments.map(doc => (
              <label
                key={doc.id}
                className="flex items-center gap-3 bg-slate-950 border border-slate-800 rounded-lg p-3 cursor-pointer hover:border-indigo-500/50"
              >
                <input
                  type={config.max === 1 ? 'radio' : 'checkbox'}
                  name="research-document"
                  checked={validIds.includes(doc.id)}
                  onChange={() => toggle(doc.id)}
                  disabled={
                    loading ||
                    (
                      config.max > 1 &&
                      validIds.length >= config.max &&
                      !validIds.includes(doc.id)
                    )
                  }
                  className="accent-indigo-500"
                />

                <span className="text-sm break-all">
                  {doc.filename}
                </span>
              </label>
            ))}

          </div>

          {mode !== 'summary' && (
            <div>
              <label className="block text-sm mb-2">
                {mode === 'comparison'
                  ? 'Comparison focus (optional)'
                  : 'Research objective'}
              </label>

              <textarea
                value={objective}
                onChange={event => setObjective(event.target.value)}
                maxLength={mode === 'comparison' ? 1000 : 2000}
                rows={4}
                disabled={loading}
                className={inputClass}
                placeholder={
                  mode === 'comparison'
                    ? 'Compare methodologies, technologies and findings...'
                    : 'Describe what you want to investigate...'
                }
              />
            </div>
          )}

          {mode === 'visualization' && (
            <div>
              <label className="block text-sm mb-2">
                Chart type
              </label>

              <select
                value={chartType}
                onChange={event => setChartType(event.target.value)}
                disabled={loading}
                className={inputClass}
              >
                <option value="auto">Automatic</option>
                <option value="bar">Bar chart</option>
                <option value="line">Line chart</option>
                <option value="pie">Pie chart</option>
              </select>
            </div>
          )}

          <button
            type="submit"
            disabled={!canSubmit || loading}
            className={`${buttonClass} flex items-center gap-2`}
          >
            {loading && (
              <LoaderCircle size={17} className="animate-spin" />
            )}

            {loading ? 'Analyzing documents...' : config.action}
          </button>

          {error && (
            <div className="text-red-400 bg-red-500/10 rounded-lg p-3 text-sm">
              {error}
            </div>
          )}

        </form>

        {result && (
          <>
            {result.truncated && (
              <div className="mt-4 text-amber-300 text-sm">
                Context limit reached. Used {result.chunks_used} of
                {' '}{result.total_chunks} document chunks.
              </div>
            )}

            <ResearchResult
              key={revision}
              workspaceId={workspaceId}
              title={config.title}
              content={
                mode === 'visualization'
                  ? result.visualization?.explanation
                  : result[mode]
              }
              sources={result.sources || []}
              noteType={mode === 'visualization' ? null : mode}
            >
              {mode === 'visualization' && (
                <Visualization visualization={result.visualization} />
              )}
            </ResearchResult>
          </>
        )}

      </div>
    </div>
  );
}
