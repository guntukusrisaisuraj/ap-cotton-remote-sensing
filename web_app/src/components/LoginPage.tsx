import React, { useState } from 'react';
import {
  CheckCircle2,
  Globe2,
  Layers,
  Lock,
  Mail,
  Satellite,
  ShieldCheck,
  Sprout,
} from 'lucide-react';
import { loginUser } from '../api';
import { UserProfile } from '../types';

interface LoginPageProps {
  onLoginSuccess: (user: UserProfile, token: string) => void;
}

export const LoginPage: React.FC<LoginPageProps> = ({ onLoginSuccess }) => {
  const [email, setEmail] = useState('agronomist@apcotton.gov.in');
  const [password, setPassword] = useState('Sentinel2@AP2026');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email.trim() || !password.trim()) {
      setError('Please enter both your email address and password.');
      return;
    }
    setLoading(true);
    try {
      const res = await loginUser(email.trim(), password);
      onLoginSuccess(res.user, res.token);
    } catch (err: any) {
      setError(err.message || 'Unable to sign in. Please verify your credentials.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-slate-50">
      {/* Left Agricultural & Remote Sensing Visual Panel */}
      <div className="lg:w-7/12 bg-gradient-to-br from-green-950 via-green-900 to-emerald-900 text-white p-8 lg:p-14 flex flex-col justify-between relative overflow-hidden">
        {/* Decorative subtle grid background */}
        <div
          className="absolute inset-0 opacity-10 pointer-events-none"
          style={{
            backgroundImage:
              'radial-gradient(circle at 2px 2px, rgba(255,255,255,0.6) 1px, transparent 0)',
            backgroundSize: '28px 28px',
          }}
        />

        {/* Brand Header */}
        <div className="relative z-10 flex items-center gap-3.5">
          <div className="w-12 h-12 rounded-2xl bg-green-600/90 border border-green-400/40 flex items-center justify-center shadow-lg">
            <Satellite className="w-6 h-6 text-white" />
          </div>
          <div>
            <span className="text-xl font-extrabold tracking-tight text-white block">
              AgriSense <span className="text-green-400">AI</span>
            </span>
            <span className="text-xs font-medium text-green-200/90 uppercase tracking-wider">
              Andhra Pradesh Remote Sensing &amp; Crop Intelligence Platform
            </span>
          </div>
        </div>

        {/* Hero Copy */}
        <div className="relative z-10 my-10 lg:my-0 max-w-xl">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-green-800/80 border border-green-600/50 text-green-200 text-xs font-semibold mb-6">
            <Sprout className="w-4 h-4 text-green-400" />
            <span>Sentinel-2 L2A Multispectral Cotton Field Detection</span>
          </div>
          <h1 className="text-3xl lg:text-5xl font-extrabold tracking-tight leading-tight text-white mb-5">
            Precision Satellite Mapping for Cotton Field Intelligence
          </h1>
          <p className="text-green-100/90 text-base lg:text-lg leading-relaxed mb-8">
            Inspect administrative district boundaries across Andhra Pradesh, run multi-date
            spectral persistence field detection, analyze vegetation indices (NDVI, EVI, SAVI,
            NDRE, NDWI), and delineate custom farm boundaries in real time.
          </p>

          {/* Key Platform Highlights */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="bg-green-900/60 backdrop-blur-sm border border-green-700/50 rounded-xl p-4">
              <div className="flex items-center gap-2 text-green-300 font-bold text-sm mb-1">
                <Globe2 className="w-4 h-4 text-green-400" />
                <span>26 AP Districts</span>
              </div>
              <p className="text-xs text-green-100/80">
                Authoritative V2.0 statewide district coverage &amp; crosswalk.
              </p>
            </div>
            <div className="bg-green-900/60 backdrop-blur-sm border border-green-700/50 rounded-xl p-4">
              <div className="flex items-center gap-2 text-green-300 font-bold text-sm mb-1">
                <Layers className="w-4 h-4 text-green-400" />
                <span>Three Evidence Layers</span>
              </div>
              <p className="text-xs text-green-100/80">
                Legacy candidates, pilot spectral regions &amp; experimental model outputs.
              </p>
            </div>
            <div className="bg-green-900/60 backdrop-blur-sm border border-green-700/50 rounded-xl p-4">
              <div className="flex items-center gap-2 text-green-300 font-bold text-sm mb-1">
                <ShieldCheck className="w-4 h-4 text-green-400" />
                <span>Audited Telemetry</span>
              </div>
              <p className="text-xs text-green-100/80">
                10m/20m Sentinel-2 L2A spectral indices &amp; custom polygon drawing.
              </p>
            </div>
          </div>
        </div>

        {/* Footer Metadata */}
        <div className="relative z-10 flex flex-wrap items-center justify-between gap-4 text-xs text-green-300/80 border-t border-green-800/60 pt-5">
          <span>CRS: EPSG:4326 (WGS84) / UTM 43N &amp; 44N</span>
          <span>Scenes: S2A_T43PHS &bull; S2B_T44PLA &bull; S2A_T44QPD</span>
        </div>
      </div>

      {/* Right Authentication Form Panel */}
      <div className="lg:w-5/12 flex items-center justify-center p-6 sm:p-12 bg-white">
        <div className="w-full max-w-md">
          <div className="mb-8">
            <span className="inline-block px-3 py-1 rounded-md bg-green-50 text-green-700 font-bold text-xs uppercase tracking-wider border border-green-200 mb-3">
              Authorized Portal Access
            </span>
            <h2 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
              Sign in to AgriSense AI
            </h2>
            <p className="text-sm text-slate-600 mt-1.5">
              Enter your agricultural analyst credentials to access the V2.0 Statewide Cotton Detection workspace.
            </p>
          </div>

          {error && (
            <div className="mb-5 p-3.5 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs font-medium">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-5">
            <div>
              <label className="block text-xs font-bold uppercase tracking-wider text-slate-700 mb-2">
                Email Address
              </label>
              <div className="relative">
                <Mail className="w-5 h-5 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@organization.gov.in"
                  className="w-full pl-11 pr-4 py-3 rounded-xl border border-slate-300 focus:border-green-600 focus:ring-2 focus:ring-green-600/20 text-sm text-slate-900 font-medium outline-none transition"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold uppercase tracking-wider text-slate-700 mb-2">
                Password
              </label>
              <div className="relative">
                <Lock className="w-5 h-5 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="w-full pl-11 pr-4 py-3 rounded-xl border border-slate-300 focus:border-green-600 focus:ring-2 focus:ring-green-600/20 text-sm text-slate-900 font-medium outline-none transition"
                />
              </div>
            </div>

            <div className="flex items-center justify-between text-xs">
              <label className="flex items-center gap-2 text-slate-600 font-medium cursor-pointer">
                <input
                  type="checkbox"
                  defaultChecked
                  className="rounded border-slate-300 text-green-600 focus:ring-green-500"
                />
                <span>Keep my session active</span>
              </label>
              <button
                type="button"
                onClick={() => {
                  setEmail('agronomist@apcotton.gov.in');
                  setPassword('Sentinel2@AP2026');
                }}
                className="text-green-700 hover:text-green-800 font-semibold"
              >
                Fill Demo Credentials
              </button>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3.5 px-6 rounded-xl bg-green-700 hover:bg-green-800 disabled:bg-green-400 text-white font-bold text-sm shadow-lg shadow-green-700/25 transition flex items-center justify-center gap-2"
            >
              {loading ? (
                <span>Authenticating Session...</span>
              ) : (
                <>
                  <span>Launch Geospatial Workspace</span>
                  <CheckCircle2 className="w-4 h-4" />
                </>
              )}
            </button>
          </form>

          {/* Scientific Integrity Notice */}
          <div className="mt-8 p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-600 leading-relaxed">
            <p className="font-bold text-slate-800 mb-1">
              Connected to Verified V2.0 Statewide Cotton Detection Backend
            </p>
            Serving authoritative 26-district administrative boundaries, Sentinel-2 L2A vegetation indices,
            and experimental model outputs on port 8000.
          </div>
        </div>
      </div>
    </div>
  );
};
