import { useState } from "react";
import Markdown from "react-markdown";
import { llmChat } from "../api";

interface Message {
  role: 'user' | 'bot';
  text: string;
}

export default function LLMChat({ defaultSymbols = [] }: { defaultSymbols: string[] }) {
  const [msg, setMsg] = useState("");
  const [history, setHistory] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);

  const send = () => {
    if (!msg) return;

    const userMsg = msg;
    setMsg("");
    setHistory(prev => [...prev, { role: 'user', text: userMsg }]);
    setLoading(true);

    llmChat(userMsg, defaultSymbols).then((res) => {
      setHistory(prev => [...prev, { role: 'bot', text: res.data.answer }]);
    }).catch(() => {
      setHistory(prev => [...prev, { role: 'bot', text: "Error de conexión." }]);
    }).finally(() => {
      setLoading(false);
    });
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '500px', border: '1px solid #e0e0e0', borderRadius: 8, overflow: 'hidden' }}>
      {/* Chat History Area */}
      <div style={{ flex: 1, padding: 20, overflowY: 'auto', backgroundColor: '#f9f9f9', display: 'flex', flexDirection: 'column', gap: 15 }}>
        {history.length === 0 && <p style={{ color: '#999', textAlign: 'center' }}>Inicia una conversación con la IA de Trading...</p>}

        {history.map((m, i) => (
          <div key={i} style={{
            alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
            maxWidth: '80%',
            backgroundColor: m.role === 'user' ? '#2962FF' : '#fff',
            color: m.role === 'user' ? '#fff' : '#333',
            padding: '12px 16px',
            borderRadius: 12,
            boxShadow: m.role === 'bot' ? '0 2px 5px rgba(0,0,0,0.05)' : 'none',
            border: m.role === 'bot' ? '1px solid #eee' : 'none'
          }}>
            <div className="markdown-body" style={{ fontSize: '0.95rem', lineHeight: 1.6 }}>
              <Markdown>{m.text}</Markdown>
            </div>
          </div>
        ))}

        {loading && (
          <div style={{ alignSelf: 'flex-start', backgroundColor: '#fff', padding: '10px 15px', borderRadius: 12, border: '1px solid #eee' }}>
            <span style={{ color: '#666' }}>🤖 Analizando mercado...</span>
          </div>
        )}
      </div>

      {/* Input Area */}
      <div style={{ padding: 15, borderTop: '1px solid #eee', backgroundColor: '#fff', display: 'flex', gap: 10 }}>
        <textarea
          rows={1}
          style={{ flex: 1, padding: 10, borderRadius: 6, border: '1px solid #ddd', resize: 'none' }}
          placeholder="Pregunta sobre ETH, tendencias, señales..."
          value={msg}
          onChange={(e) => setMsg(e.target.value)}
          onKeyDown={handleKeyPress}
        />
        <button
          onClick={send}
          disabled={loading}
          style={{
            padding: '0 20px',
            borderRadius: 6,
            backgroundColor: loading ? '#ccc' : '#2962FF',
            color: 'white',
            border: 'none',
            cursor: loading ? 'not-allowed' : 'pointer',
            fontWeight: 'bold'
          }}
        >
          {loading ? '...' : 'Enviar'}
        </button>
      </div>
    </div>
  );
}
