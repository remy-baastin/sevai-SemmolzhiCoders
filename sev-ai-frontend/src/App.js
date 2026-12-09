import React, { useState, useEffect } from 'react';
import ChatInterface from './components/ChatInterface';
import DocumentUpload from './components/DocumentUpload';
import ProfileForm from './components/ProfileForm';
import ThemeToggle from './components/ThemeToggle';
import SchemeChecklist from './components/SchemeChecklist'; // <--- IMPORT THIS

const API_BASE_URL = 'http://localhost:8000';

function App() {
  const [darkMode, setDarkMode] = useState(false);
  const [userProfile, setUserProfile] = useState({
    name: '',
    age: 0,
    income: 0,
    occupation: ''
  });
  const [profileComplete, setProfileComplete] = useState(false);
  
  // --- NEW STATE: TRACK ACTIVE CHECKLIST ---
  const [activeManifest, setActiveManifest] = useState(null);

  useEffect(() => {
    const savedTheme = localStorage.getItem('theme');
    if (savedTheme === 'dark') {
      setDarkMode(true);
      document.documentElement.classList.add('dark');
    }
  }, []);

  const toggleDarkMode = () => {
    setDarkMode(!darkMode);
    if (!darkMode) {
      document.documentElement.classList.add('dark');
      localStorage.setItem('theme', 'dark');
    } else {
      document.documentElement.classList.remove('dark');
      localStorage.setItem('theme', 'light');
    }
  };

  const handleProfileUpdate = (profile) => {
    setUserProfile(profile);
    setProfileComplete(profile.name.trim() !== '');
  };

  // --- NEW HANDLER: SWITCH TO CHECKLIST VIEW ---
  const handleActionTriggered = (actionData) => {
    if (actionData.action === "INITIATE_FLOW") {
      setActiveManifest(actionData.manifest);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 transition-colors duration-200">
      {/* Header */}
      <header className="bg-white dark:bg-gray-800 shadow-sm border-b border-gray-200 dark:border-gray-700">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-3">
              <div className="w-10 h-10 bg-gradient-to-br from-blue-500 to-purple-600 rounded-lg flex items-center justify-center shadow-md">
                <span className="text-white text-xl font-bold">S</span>
              </div>
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white tracking-tight">
                Sev-ai
              </h1>
            </div>
            <ThemeToggle darkMode={darkMode} toggleDarkMode={toggleDarkMode} />
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {!profileComplete ? (
          <div className="max-w-2xl mx-auto">
            <ProfileForm onProfileSubmit={handleProfileUpdate} />
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            
            {/* --- DYNAMIC MAIN VIEW (CHAT OR CHECKLIST) --- */}
            <div className="lg:col-span-2">
              {activeManifest ? (
                <SchemeChecklist 
                  manifest={activeManifest}
                  username={userProfile.name}
                  apiBaseUrl={API_BASE_URL}
                  onBack={() => setActiveManifest(null)} // Close checklist
                />
              ) : (
                <ChatInterface 
                  userProfile={userProfile} 
                  apiBaseUrl={API_BASE_URL}
                  onActionTriggered={handleActionTriggered} // Listen for trigger
                />
              )}
            </div>

            {/* Sidebar */}
            <div className="space-y-6">
              {/* User Profile Card */}
              <div className="bg-white dark:bg-gray-800 rounded-lg shadow-md p-6 border border-gray-200 dark:border-gray-700">
                <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">
                  Your Profile
                </h2>
                <div className="space-y-2 text-sm">
                  <p className="text-gray-700 dark:text-gray-300">
                    <span className="font-medium">Name:</span> {userProfile.name}
                  </p>
                  {userProfile.age > 0 && (
                    <p className="text-gray-700 dark:text-gray-300">
                      <span className="font-medium">Age:</span> {userProfile.age}
                    </p>
                  )}
                  {userProfile.occupation && (
                    <p className="text-gray-700 dark:text-gray-300">
                      <span className="font-medium">Occupation:</span> {userProfile.occupation}
                    </p>
                  )}
                </div>
                <button
                  onClick={() => setProfileComplete(false)}
                  className="mt-4 w-full px-4 py-2 text-sm font-medium text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-gray-700 rounded-lg transition-colors"
                >
                  Edit Profile
                </button>
              </div>

              {/* Document Upload */}
              <DocumentUpload 
                username={userProfile.name} 
                apiBaseUrl={API_BASE_URL}
              />
            </div>
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="mt-auto py-6 text-center text-sm text-gray-600 dark:text-gray-400">
        <p>Sev-ai Autonomous Agent • Powered by FastAPI</p>
      </footer>
    </div>
  );
}

export default App;