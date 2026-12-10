import { NavLink, Route, Routes, Link } from 'react-router-dom';
import { Layers } from 'lucide-react';
import Home from './pages/Home';
import Schemes from './pages/Schemes';
import SchemeDetailPage from './pages/SchemeDetail';
import Chat from './pages/Chat';
import Profile from './pages/Profile';
import Applications from './pages/Applications';

const NAV = [
  { to: '/', label: 'Home', end: true },
  { to: '/schemes', label: 'Schemes' },
  { to: '/chat', label: 'Ask Sev-ai' },
  { to: '/profile', label: 'My profile' },
  { to: '/applications', label: 'Applications' },
];

export default function App() {
  return (
    <div className="min-h-screen flex flex-col">
      <header className="bg-white border-b border-gray-200 sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 h-16 flex items-center gap-6">
          <Link to="/" className="flex items-center gap-2 font-extrabold text-lg">
            <span className="w-8 h-8 rounded-lg bg-blue-600 text-white flex items-center justify-center">
              <Layers className="w-5 h-5" />
            </span>
            Sev-ai
          </Link>
          <nav className="ml-auto flex gap-1 overflow-x-auto text-sm">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.end}
                className={({ isActive }) =>
                  `px-3 py-2 rounded-lg whitespace-nowrap font-medium ${isActive ? 'text-blue-600 bg-blue-50' : 'text-gray-600 hover:text-gray-900'}`
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <main className="flex-1">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/schemes" element={<Schemes />} />
          <Route path="/schemes/:id" element={<SchemeDetailPage />} />
          <Route path="/chat" element={<Chat />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/applications" element={<Applications />} />
          <Route path="*" element={<div className="max-w-6xl mx-auto px-4 py-16 text-gray-500">Page not found.</div>} />
        </Routes>
      </main>
      <footer className="border-t border-gray-200 bg-white">
        <div className="max-w-6xl mx-auto px-4 py-6 text-xs text-gray-500 flex flex-wrap gap-x-6 gap-y-2">
          <span>Scheme data: myScheme (Government of India), 3,397 schemes.</span>
          <span>Documents are read on your device; the server only stores derived facts like your state or age.</span>
          <span>Not an official government service. Always confirm on the scheme's official page.</span>
        </div>
      </footer>
    </div>
  );
}
