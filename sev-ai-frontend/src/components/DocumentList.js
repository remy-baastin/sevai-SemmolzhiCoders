import React, { useEffect, useState } from 'react';
import { FileText, RefreshCw, File, Trash2 } from 'lucide-react';

const DocumentList = ({ username, apiBaseUrl, refreshTrigger }) => {
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(false);

  const fetchDocs = async () => {
    if (!username) return;
    setLoading(true);
    try {
      // Add timestamp to prevent browser caching
      const response = await fetch(`${apiBaseUrl}/api/user_data/${username}?t=${Date.now()}`);
      const data = await response.json();
      
      console.log("📥 Fetched Docs:", data.documents);
      setDocuments(data.documents || []);
    } catch (error) {
      console.error("Failed to fetch documents:", error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDocs();
  }, [username, refreshTrigger]);

  if (!username) return null;

  return (
    <div className="bg-white dark:bg-gray-800 rounded-lg shadow-md p-6 border border-gray-200 dark:border-gray-700">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2">
          <FileText className="text-blue-500" size={20} />
          My Documents
        </h2>
        <button 
          onClick={fetchDocs} 
          className="p-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-full transition-colors"
          title="Refresh List"
        >
            <RefreshCw size={16} className={`text-gray-500 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {documents.length === 0 ? (
        <p className="text-sm text-gray-500 dark:text-gray-400 italic text-center py-4 bg-gray-50 dark:bg-gray-900 rounded-lg">
          No documents uploaded yet.
        </p>
      ) : (
        <div className="space-y-3">
          {documents.map((doc, idx) => (
            <div key={idx} className="flex items-start p-3 bg-gray-50 dark:bg-gray-700/50 rounded-lg border border-gray-100 dark:border-gray-700 hover:border-blue-200 transition-colors">
              <div className="mt-1 mr-3 text-blue-500">
                <File size={16} />
              </div>
              <div className="min-w-0 flex-1">
                {/* ROBUST NAME CHECKING */}
                <p className="text-sm font-medium text-gray-900 dark:text-white truncate">
                  {doc.type && doc.type !== "Unknown" 
                    ? doc.type 
                    : (doc.document_type || "Unclassified Document")}
                </p>
                
                {doc.id_number && (
                  <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5 font-mono">
                    ID: {doc.id_number}
                  </p>
                )}
                
                 {/* Mini Badges for extracted data */}
                 <div className="flex flex-wrap gap-1 mt-2">
                    {Object.entries(doc.data || {}).slice(0, 3).map(([key, val]) => (
                        <span key={key} className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-medium bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200">
                            {key}: {val}
                        </span>
                    ))}
                 </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default DocumentList;