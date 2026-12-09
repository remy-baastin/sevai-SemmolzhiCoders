import React, { useState } from 'react';
import { Upload, CheckCircle, XCircle, ArrowRight, ArrowLeft, Loader, FileText } from 'lucide-react';

const SchemeChecklist = ({ manifest, username, apiBaseUrl, onBack }) => {
  // We keep a local copy of the checklist to update it in real-time as user uploads docs
  const [checklist, setChecklist] = useState(manifest.checklist || []);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [executionResult, setExecutionResult] = useState(null);

  // Check if all items are 'available'
  const isReady = checklist.every(item => item.status === 'available');

  const handleFileUpload = async (itemIndex, file) => {
    const formData = new FormData();
    formData.append('username', username);
    formData.append('file', file);

    try {
      // 1. Upload the file
      const response = await fetch(`${apiBaseUrl}/api/extract_from_doc?username=${username}`, {
        method: 'POST',
        body: formData,
      });
      const data = await response.json();

      if (data.status === 'success') {
        // 2. Update the specific item in the checklist to 'available'
        const updatedChecklist = [...checklist];
        updatedChecklist[itemIndex] = { 
          ...updatedChecklist[itemIndex], 
          status: 'available',
          value: 'Uploaded' // Mark as filled
        };
        setChecklist(updatedChecklist);
      } else {
        alert('Upload failed: ' + data.message);
      }
    } catch (error) {
      console.error('Upload error:', error);
      alert('Error uploading document');
    }
  };

  const handleInputChange = (index, value) => {
    const updatedChecklist = [...checklist];
    updatedChecklist[index].value = value;
    // Simple validation: if text is not empty, mark available
    updatedChecklist[index].status = value.trim() ? 'available' : 'missing';
    setChecklist(updatedChecklist);
  };

  const executeRPA = async () => {
    setIsSubmitting(true);
    
    // Convert checklist items into a data object for the backend
    const confirmedData = checklist.reduce((acc, item) => {
      acc[item.item] = item.value || true; 
      return acc;
    }, {});

    try {
      const response = await fetch(`${apiBaseUrl}/api/execute_rpa`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_name: username,
          target_scheme: manifest.target_scheme || manifest.scheme_name, 
          confirmed_data: confirmedData
        })
      });

      const result = await response.json();
      setExecutionResult(result);

    } catch (error) {
      console.error('Execution error:', error);
      setExecutionResult({ status: 'error', message: 'Failed to start automation.' });
    } finally {
      setIsSubmitting(false);
    }
  };

  // --- RENDER: SUCCESS STATE ---
  if (executionResult) {
    return (
      <div className="bg-white dark:bg-gray-800 rounded-lg shadow-lg p-8 text-center animate-fade-in h-full flex flex-col items-center justify-center">
        <div className="w-20 h-20 bg-green-100 text-green-600 rounded-full flex items-center justify-center mb-6">
          <CheckCircle size={40} />
        </div>
        <h2 className="text-2xl font-bold text-gray-900 dark:text-white mb-2">Application Launched!</h2>
        <p className="text-gray-600 dark:text-gray-300 mb-6">{executionResult.message}</p>
        
        {executionResult.rpa_result?.message && (
             <div className="bg-blue-50 dark:bg-gray-700 p-4 rounded-md mb-6 text-left w-full max-w-md">
                <p className="font-mono text-sm text-blue-800 dark:text-blue-200">
                    🤖 System: {executionResult.rpa_result.message}
                </p>
             </div>
        )}

        <button 
          onClick={onBack}
          className="px-6 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-colors"
        >
          Return to Chat
        </button>
      </div>
    );
  }

  // --- RENDER: CHECKLIST STATE ---
  return (
    <div className="bg-white dark:bg-gray-800 rounded-lg shadow-lg overflow-hidden flex flex-col h-[600px] border border-gray-200 dark:border-gray-700">
      {/* Header */}
      <div className="p-4 border-b border-gray-200 dark:border-gray-700 flex items-center justify-between bg-blue-50 dark:bg-gray-900">
        <div className="flex items-center space-x-3">
            <button onClick={onBack} className="p-2 hover:bg-gray-200 dark:hover:bg-gray-700 rounded-full transition-colors" title="Back to Chat">
                <ArrowLeft size={20} className="text-gray-600 dark:text-gray-400" />
            </button>
            <div>
                <h2 className="text-lg font-bold text-gray-900 dark:text-white flex items-center gap-2">
                   <FileText size={20} className="text-blue-600"/> Application Checklist
                </h2>
                <p className="text-sm text-blue-600 dark:text-blue-400 font-medium">
                Target: {manifest.scheme_name || manifest.target_scheme}
                </p>
            </div>
        </div>
        <div className="text-sm font-semibold text-gray-500 bg-white dark:bg-gray-800 px-3 py-1 rounded-full border border-gray-200 dark:border-gray-700">
            {checklist.filter(i => i.status === 'available').length} / {checklist.length} Ready
        </div>
      </div>

      {/* Checklist Body */}
      <div className="flex-1 overflow-y-auto p-6 space-y-4">
        {checklist.map((item, index) => (
          <div 
            key={index} 
            className={`flex items-center justify-between p-4 rounded-lg border transition-all ${
              item.status === 'available' 
                ? 'border-green-200 bg-green-50/50 dark:bg-green-900/10 dark:border-green-800' 
                : 'border-amber-200 bg-amber-50/50 dark:bg-amber-900/10 dark:border-amber-800'
            }`}
          >
            <div className="flex items-center space-x-4 flex-1">
              {item.status === 'available' ? (
                <CheckCircle className="text-green-500 shrink-0" size={24} />
              ) : (
                <XCircle className="text-amber-500 shrink-0" size={24} />
              )}
              
              <div className="flex-1">
                <h3 className="font-semibold text-gray-900 dark:text-white">{item.item}</h3>
                <p className="text-xs text-gray-500 dark:text-gray-400 capitalize flex items-center gap-1">
                    {item.type} • <span className={item.status === 'available' ? "text-green-600" : "text-amber-600"}>{item.status === 'available' ? 'Ready' : 'Required'}</span>
                </p>
              </div>
            </div>

            {/* Actions */}
            <div className="ml-4 w-1/3">
              {item.status === 'available' ? (
                <div className="text-sm font-medium text-green-700 dark:text-green-400 text-right bg-white/50 dark:bg-black/20 px-3 py-1 rounded">
                    {item.value || "Confirmed"}
                </div>
              ) : (
                item.type === 'document' ? (
                  <label className="flex items-center justify-center w-full px-3 py-2 bg-white dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded-md cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-600 transition-colors text-sm shadow-sm">
                    <Upload size={14} className="mr-2" />
                    <span>Upload</span>
                    <input 
                        type="file" 
                        className="hidden" 
                        onChange={(e) => handleFileUpload(index, e.target.files[0])}
                    />
                  </label>
                ) : (
                  <input
                    type="text"
                    placeholder={`Enter ${item.item}`}
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-700 text-sm focus:ring-2 focus:ring-blue-500 outline-none transition-shadow"
                    onChange={(e) => handleInputChange(index, e.target.value)}
                  />
                )
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Footer / Action Button */}
      <div className="p-4 border-t border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900">
        <button
          onClick={executeRPA}
          disabled={!isReady || isSubmitting}
          className={`w-full py-3 px-4 rounded-lg flex items-center justify-center font-bold text-lg transition-all transform duration-200 ${
            isReady && !isSubmitting
              ? 'bg-gradient-to-r from-blue-600 to-purple-600 text-white hover:shadow-lg hover:-translate-y-0.5'
              : 'bg-gray-300 dark:bg-gray-700 text-gray-500 cursor-not-allowed'
          }`}
        >
          {isSubmitting ? (
            <>
              <Loader className="animate-spin mr-2" /> Starting Automation...
            </>
          ) : (
            <>
              Start Application <ArrowRight className="ml-2" />
            </>
          )}
        </button>
      </div>
    </div>
  );
};

export default SchemeChecklist;