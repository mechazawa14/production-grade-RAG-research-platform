
import {
  useCallback, useEffect, useRef, useState
} from 'react';

import {
  MessageSquare, FileText, GitCompare,
  NotebookPen, ClipboardList, ChartNoAxesColumn,
  FolderOpen, AlertCircle, RefreshCw
} from 'lucide-react';

import Auth from './components/Auth';
import Sidebar from './components/Sidebar';
import Chat from './components/Chat';

import Summary from './components/Summary';
import Compare from './components/Compare';
import Notes from './components/Notes';
import Reports from './components/Reports';
import Charts from './components/Charts';

import {
  clearAccessToken,
  listWorkspaces,
  listDocuments,
  getErrorMessage
} from './api';

const tabs = [
  { name: 'Chat', icon: MessageSquare },
  { name: 'Summary', icon: FileText },
  { name: 'Compare', icon: GitCompare },
  { name: 'Notes', icon: NotebookPen },
  { name: 'Reports', icon: ClipboardList },
  { name: 'Charts', icon: ChartNoAxesColumn }
];

export default function App() {
  const [email, setEmail] = useState(null);
  const [workspaces, setWorkspaces] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [activeTab, setActiveTab] = useState('Chat');
  const [error, setError] = useState('');

  const activeIdRef = useRef(null);
  const sessionRef = useRef(0);
  const documentRequestRef = useRef(0);

  const activeWorkspace = workspaces.find(
    workspace => workspace.id === activeId
  );

  const logout = useCallback(() => {
    clearAccessToken();

    sessionRef.current += 1;
    activeIdRef.current = null;
    documentRequestRef.current += 1;

    setEmail(null);
    setWorkspaces([]);
    setActiveId(null);
    setDocuments([]);
    setSelectedIds([]);
    setActiveTab('Chat');
    setError('');
  }, []);

  useEffect(() => {
    window.addEventListener('auth-expired', logout);

    return () => {
      window.removeEventListener('auth-expired', logout);
    };
  }, [logout]);

  const selectWorkspace = useCallback((id) => {
    if (activeIdRef.current === id) return;

    activeIdRef.current = id;
    documentRequestRef.current += 1;

    setActiveId(id);
    setDocuments([]);
    setSelectedIds([]);
    setActiveTab('Chat');
    setError('');
  }, []);

  const refreshWorkspaces = useCallback(async () => {
    const session = sessionRef.current;

    try {
      const result = await listWorkspaces();

      if (session !== sessionRef.current) return;

      const items = Array.isArray(result)
        ? result
        : result.workspaces;

      if (!Array.isArray(items)) {
        throw new Error('Unexpected workspace list format.');
      }

      setWorkspaces(items);
      setError('');

      if (!items.some(
        item => item.id === activeIdRef.current
      )) {
        selectWorkspace(items[0]?.id ?? null);
      }

    } catch (err) {
      if (session === sessionRef.current) {
        setError(getErrorMessage(err));
      }
    }
  }, [selectWorkspace]);

  const refreshDocuments = useCallback(async (id) => {
    if (!id) return;

    const session = sessionRef.current;
    const requestId = ++documentRequestRef.current;

    try {
      const result = await listDocuments(id);

      if (
        session !== sessionRef.current ||
        activeIdRef.current !== id ||
        requestId !== documentRequestRef.current
      ) return;

      const items = Array.isArray(result)
        ? result
        : result.documents;

      if (!Array.isArray(items)) {
        throw new Error('Unexpected document list format.');
      }

      setDocuments(items);

      setSelectedIds(previous =>
        previous.filter(selectedId =>
          items.some(doc =>
            doc.id === selectedId &&
            doc.status === 'ready'
          )
        )
      );

    } catch (err) {
      if (
        session === sessionRef.current &&
        activeIdRef.current === id &&
        requestId === documentRequestRef.current
      ) {
        setError(getErrorMessage(err));
      }
    }
  }, []);

  useEffect(() => {
    if (email) {
      refreshWorkspaces();
    }
  }, [email, refreshWorkspaces]);

  useEffect(() => {
    if (!email || !activeId) return;

    let stopped = false;
    let timer;

    async function poll() {
      await refreshDocuments(activeId);

      if (!stopped) {
        timer = setTimeout(poll, 3000);
      }
    }

    poll();

    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [email, activeId, refreshDocuments]);

  function toggleDocument(id) {
    setSelectedIds(previous =>
      previous.includes(id)
        ? previous.filter(item => item !== id)
        : [...previous, id]
    );
  }

  if (!email) {
    return <Auth onLogin={setEmail} />;
  }

  return (
    <div className="flex flex-col md:flex-row md:h-screen bg-slate-950 text-slate-200 md:overflow-hidden">

      <Sidebar
        email={email}
        workspaces={workspaces}
        activeWorkspace={activeWorkspace}
        documents={documents}
        selectedIds={selectedIds}
        onSelectWorkspace={selectWorkspace}
        onWorkspacesChanged={refreshWorkspaces}
        onDocumentsChanged={refreshDocuments}
        onToggleDocument={toggleDocument}
        onLogout={logout}
      />

      <main className="flex flex-col flex-1 min-w-0 min-h-[75vh] md:min-h-0">

        {error && (
          <div className="flex items-center gap-2 bg-red-500/10 border-b border-red-500/20 text-red-400 p-3 text-sm">

            <AlertCircle size={16} />

            <span className="flex-1">
              {error}
            </span>

            <button
              onClick={() => {
                setError('');
                refreshWorkspaces();
                refreshDocuments(activeId);
              }}
            >
              <RefreshCw size={16} />
            </button>

          </div>
        )}

        {!activeWorkspace ? (
          <div className="flex-1 flex flex-col items-center justify-center text-center p-8">

            <FolderOpen size={60} className="text-indigo-400 mb-6" />

            <h2 className="text-2xl font-bold text-white">
              Your research starts here
            </h2>

            <p className="text-slate-400 mt-3">
              Create or select a workspace from the sidebar.
            </p>

          </div>
        ) : (
          <>
            <header className="bg-slate-900/50 border-b border-slate-800 px-6 pt-5">

              <div className="flex items-center justify-between gap-4 mb-5">

                <div>
                  <h2 className="text-xl font-bold text-white">
                    {activeWorkspace.name}
                  </h2>

                  <p className="text-xs text-slate-500 mt-1">
                    Workspace #{activeWorkspace.id}
                    {' · '}
                    {documents.length} documents
                  </p>
                </div>

                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <span className="w-2 h-2 rounded-full bg-indigo-400" />
                  Research workspace
                </div>

              </div>

              <nav className="flex gap-2 overflow-x-auto">

                {tabs.map(({ name, icon: Icon }) => (
                  <button
                    key={name}
                    onClick={() => setActiveTab(name)}
                    className={`flex items-center gap-2 whitespace-nowrap px-4 py-3 text-sm border-b-2 ${
                      activeTab === name
                        ? 'text-indigo-400 border-indigo-500'
                        : 'text-slate-400 border-transparent hover:text-white'
                    }`}
                  >
                    <Icon size={16} />
                    {name}
                  </button>
                ))}

              </nav>
            </header>

            <div
              key={activeId}
              className="flex flex-col flex-1 min-h-0"
            >

              <div className={
                activeTab === 'Chat'
                  ? 'flex flex-col flex-1 min-h-0'
                  : 'hidden'
              }>
                <Chat
                  workspaceId={activeId}
                  documents={documents}
                  selectedIds={selectedIds}
                />
              </div>

              
                {activeTab === 'Summary' && (
                  <Summary
                    workspaceId={activeId}
                    documents={documents}
                    selectedIds={selectedIds}
                  />
                )}

                {activeTab === 'Compare' && (
                  <Compare
                    workspaceId={activeId}
                    documents={documents}
                    selectedIds={selectedIds}
                  />
                )}

                {activeTab === 'Notes' && (
                  <Notes workspaceId={activeId} />
                )}

                {activeTab === 'Reports' && (
                  <Reports
                    workspaceId={activeId}
                    documents={documents}
                    selectedIds={selectedIds}
                  />
                )}

                {activeTab === 'Charts' && (
                  <Charts
                    workspaceId={activeId}
                    documents={documents}
                    selectedIds={selectedIds}
                  />
                )}


            </div>
          </>
        )}

      </main>
    </div>
  );
}
