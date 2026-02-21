import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Library from './components/Library';
import PlayerV2 from './components/PlayerV2';
import './App.css';

function App() {
  return (
    <BrowserRouter>
      <div className="app-container">
        <Routes>
          <Route path="/" element={<Navigate to="/library" replace />} />
          <Route path="/library" element={<Library />} />
          <Route path="/play/:id" element={<PlayerV2 />} />
        </Routes>
      </div>
    </BrowserRouter>
  );
}

export default App;
