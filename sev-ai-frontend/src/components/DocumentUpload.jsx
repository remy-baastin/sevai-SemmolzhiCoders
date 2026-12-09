import React, { useState } from 'react';
import { Upload, CheckSquare, Loader, FileText } from 'lucide-react';

const DocumentUpload = ({ username, apiBaseUrl, onUploadSuccess }) => {
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [extractResult, setExtractResult] = useState(null); // Stores the success data

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0]);
      setExtractResult(null); // Reset result when new file selected
    }
  };

  const handleUpload = async () => {
    if (!file || !username) return;

    setUploading(true);
    setExtractResult(null);

    const formData = new FormData();
    formData.append('username', username);
    formData.append('file', file);

    try {
      const response = await fetch(`${apiBaseUrl}/api/extract_from_doc?username=${username}`, {
        method: 'POST',
        body: formData,
      });

      const data = await response.json();

      if (response.ok && data.status === 'success') {
        setExtractResult(data.data); // Show the green box
        setFile(null); 
        if (onUploadSuccess) onUploadSuccess(); // Refresh the list above
      } else {
        alert("Upload failed: " + (data.message || "Unknown error"));
      }
    } catch (error) {
      console.error('Upload Error:', error);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="bg-white dark:bg-gray-800 rounded-lg shadow-md p-6 border border-gray-200 dark:border-gray-700">
      <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">
        Upload Document
      </h2>
      
      <div className="space-y-4">
        <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                Select PDF or Image
            </label>
            <div className="flex items-center space-x-3">
                <label className="cursor-pointer bg-gray-100 hover:bg-gray-200 dark:bg-gray-700 dark:hover:bg-gray-600 text-gray-700 dark:text-gray-200 px-4 py-2 rounded-md text-sm font-medium transition-colors">
                    Choose File
                    <input 
                        type="file" 
                        className="hidden" 
                        accept=".pdf,.jpg,.jpeg,.png"
                        onChange={handleFileChange}
                    />
                </label>
                <span className="text-sm text-gray-500 dark:text-gray-400 truncate max-w-[150px]">
                    {file ? file.name : "No file chosen"}
                </span>
            </div>
        </div>

        <button
          onClick={handleUpload}
          disabled={!file || uploading}
          className={`w-full py-2.5 px-4 rounded-lg flex items-center justify-center text-white font-medium transition-all ${
            !file || uploading
              ? 'bg-blue-300 dark:bg-blue-900 cursor-not-allowed'
              : 'bg-blue-500 hover:bg-blue-600 shadow-sm hover:shadow'
          }`}
        >
          {uploading ? (
            <>
              <Loader className="animate-spin mr-2" size={18} /> Processing...
            </>
          ) : (
            'Upload & Extract'
          )}
        </button>

        {/* --- THE GREEN SUCCESS BOX --- */}
        {extractResult && (
          <div className="mt-4 p-4 bg-green-50 dark:bg-green-900/20 border border-green-100 dark:border-green-800 rounded-lg animate-fade-in">
            <div className="flex items-start mb-2">
                <CheckSquare className="text-green-600 dark:text-green-400 mt-0.5 mr-2" size={18} />
                <div className="text-sm space-y-1">
                    {/* Dynamic Profile Details */}
                    {extractResult.profile?.full_name && (
                        <p className="text-green-800 dark:text-green-200">
                            <span className="font-bold">Name:</span> {extractResult.profile.full_name}
                        </p>
                    )}
                     {extractResult.profile?.dob && (
                        <p className="text-green-800 dark:text-green-200">
                            <span className="font-bold">DOB:</span> {extractResult.profile.dob}
                        </p>
                    )}
                    {extractResult.profile?.father_name && (
                        <p className="text-green-800 dark:text-green-200">
                            <span className="font-bold">Father:</span> {extractResult.profile.father_name}
                        </p>
                    )}
                    
                    {/* Document Type List */}
                    <div className="mt-2">
                        <p className="font-bold text-green-900 dark:text-green-100">Documents Extracted:</p>
                        <ul className="list-disc list-inside text-green-700 dark:text-green-300 ml-1">
                            {extractResult.documents?.map((doc, idx) => (
                                <li key={idx}>{doc.type || "Document"}</li>
                            ))}
                        </ul>
                    </div>
                </div>
            </div>
          </div>
        )}

        <p className="text-xs text-gray-500 dark:text-gray-400 flex items-start mt-2">
            <FileText size={12} className="mr-1 mt-0.5" />
            Upload marksheets, ID cards, or certificates to auto-update your profile.
        </p>
      </div>
    </div>
  );
};

export default DocumentUpload;