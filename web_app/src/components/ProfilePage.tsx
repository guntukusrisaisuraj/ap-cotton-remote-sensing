import React from 'react';
import {
  Award,
  Building2,
  CheckCircle2,
  Database,
  Globe,
  LogOut,
  Mail,
  MapPin,
  ShieldCheck,
  User,
} from 'lucide-react';
import { UserProfile } from '../types';

interface ProfilePageProps {
  user: UserProfile;
  savedFarmsCount: number;
  onLogout: () => void;
}

export const ProfilePage: React.FC<ProfilePageProps> = ({
  user,
  savedFarmsCount,
  onLogout,
}) => {
  return (
    <div className="p-5 sm:p-8 max-w-5xl mx-auto space-y-6">
      {/* Top Profile Card */}
      <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm overflow-hidden">
        <div className="h-28 bg-gradient-to-r from-green-900 via-green-800 to-emerald-700" />
        <div className="px-6 pb-6 flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4 -mt-12">
          <div className="flex items-end gap-4">
            <div className="w-24 h-24 rounded-2xl bg-green-700 border-4 border-white shadow-md flex items-center justify-center text-white text-3xl font-extrabold">
              {user.name.charAt(0).toUpperCase()}
            </div>
            <div className="pb-1">
              <h1 className="text-2xl font-extrabold text-slate-900">{user.name}</h1>
              <p className="text-xs sm:text-sm font-semibold text-green-700">{user.role}</p>
            </div>
          </div>

          <button
            onClick={onLogout}
            className="px-4 py-2.5 rounded-xl bg-red-50 hover:bg-red-600 text-red-700 hover:text-white border border-red-200 font-bold text-xs flex items-center gap-2 transition self-start sm:self-end"
          >
            <LogOut className="w-4 h-4" />
            <span>Log Out of Session</span>
          </button>
        </div>
      </div>

      {/* Account Details & Geospatial Environment Settings */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm p-6 space-y-4">
          <h2 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
            <User className="w-4 h-4 text-green-700" />
            <span>Analyst Account Information</span>
          </h2>

          <div className="space-y-3 text-xs sm:text-sm">
            <div className="flex items-center justify-between py-2 border-b border-slate-100">
              <span className="text-slate-500 flex items-center gap-2">
                <Mail className="w-4 h-4 text-slate-400" />
                Email Address
              </span>
              <span className="font-bold text-slate-900">{user.email}</span>
            </div>

            <div className="flex items-center justify-between py-2 border-b border-slate-100">
              <span className="text-slate-500 flex items-center gap-2">
                <Building2 className="w-4 h-4 text-slate-400" />
                Organization
              </span>
              <span className="font-semibold text-slate-800 text-right max-w-[240px]">
                {user.organization}
              </span>
            </div>

            <div className="flex items-center justify-between py-2 border-b border-slate-100">
              <span className="text-slate-500 flex items-center gap-2">
                <MapPin className="w-4 h-4 text-slate-400" />
                Assigned Region
              </span>
              <span className="font-bold text-slate-800">{user.region}</span>
            </div>

            <div className="flex items-center justify-between py-2 border-b border-slate-100">
              <span className="text-slate-500 flex items-center gap-2">
                <Award className="w-4 h-4 text-slate-400" />
                Saved Farms Count
              </span>
              <span className="font-extrabold text-green-700">{savedFarmsCount} Parcels</span>
            </div>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm p-6 space-y-4">
          <h2 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
            <Database className="w-4 h-4 text-green-700" />
            <span>Connected Remote Sensing Backend</span>
          </h2>

          <div className="space-y-2.5 text-xs text-slate-600">
            <div className="p-3 rounded-xl bg-green-50/70 border border-green-200 flex items-start gap-2.5">
              <CheckCircle2 className="w-4 h-4 text-green-700 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold text-green-950">Sentinel-2 L2A Multispectral Pipeline</p>
                <p className="text-green-800/90 mt-0.5">
                  10m &amp; 20m bands (B2, B3, B4, B5, B8, B8A, B11, B12) with SCL cloud masking.
                </p>
              </div>
            </div>

            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 flex items-start gap-2.5">
              <Globe className="w-4 h-4 text-slate-700 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold text-slate-900">Administrative Boundary Integrity</p>
                <p className="text-slate-600 mt-0.5">
                  13 verified 2021 Andhra Pradesh districts (Yanam UT enclave excluded; 258
                  out-of-state coastal polygons isolated).
                </p>
              </div>
            </div>

            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 flex items-start gap-2.5">
              <ShieldCheck className="w-4 h-4 text-slate-700 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold text-slate-900">Read-Only Protected Artifacts</p>
                <p className="text-slate-600 mt-0.5">
                  Source GeoPackage (`candidate_review.gpkg`), SQLite registries, and Random Forest
                  model files are mounted strictly read-only.
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
