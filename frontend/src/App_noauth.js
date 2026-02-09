/**
 * NO-AUTH App.js
 * 
 * This is a simplified version that removes Gmail authentication.
 * Replace the original /app/frontend/src/App.js with this file for self-hosting.
 * 
 * Usage:
 *   cp /app/frontend/src/App_noauth.js /app/frontend/src/App.js
 *   cd /app/frontend && npm run build
 */

import React from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { Toaster } from 'sonner';
import SetupPageNoAuth from './pages/SetupPageNoAuth';
import './App.css';

function App() {
  return (
    <Router>
      <Toaster 
        position="top-right" 
        richColors 
        toastOptions={{
          style: { background: '#141416', border: '1px solid #1f2022', color: '#fafafa' }
        }}
      />
      <Routes>
        {/* All routes go to SetupPage - no login required */}
        <Route path="/*" element={<SetupPageNoAuth />} />
      </Routes>
    </Router>
  );
}

export default App;
