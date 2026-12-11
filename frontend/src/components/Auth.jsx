
import { useState } from 'react';
import {
  Database, Mail, Lock, ArrowRight,
  LoaderCircle, ShieldCheck
} from 'lucide-react';

import {
  login, register, getErrorMessage
} from '../api';

export default function Auth({ onLogin }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setBusy(true);

    try {
      if (mode === 'register') {
        await register(email, password);
      }

      await login(email, password);
      onLogin(email);

    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-950 p-6">

      <div className="w-full max-w-md">

        <div className="text-center mb-8">
          <div className="inline-flex p-4 rounded-2xl bg-indigo-500/10 border border-indigo-500/20 mb-5">
            <Database size={36} className="text-indigo-400" />
          </div>

          <h1 className="text-3xl font-bold text-white">
            RAG Research
          </h1>

          <p className="text-slate-400 mt-2">
            Your intelligent research workspace
          </p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 shadow-2xl">

          <h2 className="text-xl font-semibold mb-6">
            {mode === 'login'
              ? 'Welcome back'
              : 'Create your account'}
          </h2>

          <form onSubmit={handleSubmit} className="space-y-5">

            <div>
              <label className="text-sm text-slate-400">
                Email address
              </label>

              <div className="relative mt-2">
                <Mail size={18} className="absolute left-3 top-3.5 text-slate-500" />

                <input
                  type="email"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  required
                  placeholder="you@example.com"
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg pl-10 pr-4 py-3 outline-none focus:border-indigo-500"
                />
              </div>
            </div>

            <div>
              <label className="text-sm text-slate-400">
                Password
              </label>

              <div className="relative mt-2">
                <Lock size={18} className="absolute left-3 top-3.5 text-slate-500" />

                <input
                  type="password"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  required
                  placeholder="Enter password"
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg pl-10 pr-4 py-3 outline-none focus:border-indigo-500"
                />
              </div>
            </div>

            {error && (
              <div className="bg-red-500/10 border border-red-500/20 text-red-400 rounded-lg p-3 text-sm">
                {error}
              </div>
            )}

            <button
              disabled={busy}
              className="w-full flex items-center justify-center gap-2 bg-indigo-600 hover:bg-indigo-500 rounded-lg py-3 font-semibold"
            >
              {busy ? (
                <LoaderCircle size={18} className="animate-spin" />
              ) : (
                <>
                  {mode === 'login' ? 'Sign in' : 'Create account'}
                  <ArrowRight size={18} />
                </>
              )}
            </button>

          </form>

          <div className="mt-6 text-center text-sm text-slate-400">

            {mode === 'login'
              ? "Don't have an account?"
              : 'Already have an account?'}

            <button
              disabled={busy}
              onClick={() => {
                setMode(mode === 'login' ? 'register' : 'login');
                setError('');
              }}
              className="ml-2 text-indigo-400 hover:text-indigo-300"
            >
              {mode === 'login' ? 'Register' : 'Sign in'}
            </button>

          </div>
        </div>

        <div className="flex items-center justify-center gap-2 text-xs text-slate-500 mt-6">
          <ShieldCheck size={15} />
          JWT authentication · Private workspaces
        </div>

      </div>
    </div>
  );
}
