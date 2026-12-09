import React, { useState, useEffect, useRef } from 'react';
import { Send, Bot, User } from 'lucide-react';

// Add onActionTriggered prop
const ChatInterface = ({ userProfile, apiBaseUrl, onActionTriggered }) => {
  const [messages, setMessages] = useState([
    { text: `Hello ${userProfile.name}! I am Sev-ai. How can I assist you today?`, isBot: true }
  ]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!input.trim()) return;

    const userMessage = { text: input, isBot: false };
    setMessages(prev => [...prev, userMessage]);
    setInput('');
    setIsLoading(true);

    try {
      const history = messages.map(m => `${m.isBot ? 'AI' : 'User'}: ${m.text}`);
      
      const response = await fetch(`${apiBaseUrl}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_profile: userProfile,
          query: userMessage.text,
          history: history
        })
      });

      const data = await response.json();
      
      const botMessage = { text: data.response_text, isBot: true };
      setMessages(prev => [...prev, botMessage]);

      // --- CRITICAL CHANGE: DETECT CHECKLIST TRIGGER ---
      if (data.action === "INITIATE_FLOW" && data.manifest) {
        // Pass the manifest up to App.js to switch views
        if (onActionTriggered) {
             onActionTriggered(data);
        }
      }

    } catch (error) {
      console.error('Chat error:', error);
      setMessages(prev => [...prev, { text: "Sorry, I encountered an error.", isBot: true }]);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="bg-white dark:bg-gray-800 rounded-lg shadow-md h-[600px] flex flex-col border border-gray-200 dark:border-gray-700">
      <div className="flex-1 overflow-y-auto p-4 space-y-4 chat-container">
        {messages.map((msg, idx) => (
          <div key={idx} className={`flex ${msg.isBot ? 'justify-start' : 'justify-end'}`}>
             <div className={`flex max-w-[80%] ${msg.isBot ? 'flex-row' : 'flex-row-reverse'} items-end gap-2`}>
                <div className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 ${msg.isBot ? 'bg-blue-100 text-blue-600' : 'bg-purple-100 text-purple-600'}`}>
                    {msg.isBot ? <Bot size={18} /> : <User size={18} />}
                </div>
                <div className={`rounded-2xl px-4 py-3 shadow-sm ${
                msg.isBot 
                    ? 'bg-gray-100 dark:bg-gray-700 text-gray-800 dark:text-gray-200 rounded-bl-none' 
                    : 'bg-blue-600 text-white rounded-br-none'
                }`}>
                <p className="text-sm whitespace-pre-wrap leading-relaxed">{msg.text}</p>
                </div>
            </div>
          </div>
        ))}
        {isLoading && (
          <div className="flex justify-start">
             <div className="flex items-end gap-2">
                <div className="w-8 h-8 rounded-full bg-blue-100 flex items-center justify-center shrink-0 text-blue-600">
                    <Bot size={18} />
                </div>
                <div className="bg-gray-100 dark:bg-gray-700 rounded-2xl px-4 py-4 rounded-bl-none flex space-x-1">
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce delay-75"></div>
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce delay-150"></div>
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce delay-200"></div>
                </div>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      <form onSubmit={handleSend} className="p-4 border-t border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900 rounded-b-lg">
        <div className="flex space-x-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about schemes, loans, or scholarships..."
            className="flex-1 px-4 py-3 border border-gray-300 dark:border-gray-600 rounded-full bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500 outline-none transition-all shadow-sm"
            disabled={isLoading}
          />
          <button 
            type="submit"
            disabled={isLoading || !input.trim()}
            className="p-3 bg-blue-600 text-white rounded-full hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors shadow-md hover:shadow-lg"
          >
            <Send size={20} />
          </button>
        </div>
      </form>
    </div>
  );
};

export default ChatInterface;