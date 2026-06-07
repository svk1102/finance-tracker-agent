import { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { sendChatMessage } from "../api/client";
import type { ChatResponse, Transaction } from "../types";

interface ChatTurn {
  id: number;
  question: string;
  response: ChatResponse;
  activeTab: "reasoning" | "transactions";
}

const QUERY_TYPE_LABEL: Record<string, string> = {
  semantic: "Semantic",
  analytical: "Analytical",
  hybrid: "Hybrid",
};

function TransactionTable({ transactions }: { transactions: Transaction[] }) {
  if (transactions.length === 0) {
    return <p className="empty-state">No transactions matched this query.</p>;
  }
  return (
    <div className="table-wrapper">
      <table className="tx-table">
        <thead>
          <tr>
            <th>Date</th>
            <th>Description</th>
            <th>Amount</th>
            <th>Type</th>
          </tr>
        </thead>
        <tbody>
          {transactions.map((tx, i) => (
            <tr key={i}>
              <td className="mono">{tx.date}</td>
              <td>{tx.description}</td>
              <td className={`mono amount ${tx.type}`}>
                {tx.type === "debit" ? "−" : "+"}₹{Math.abs(tx.amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}
              </td>
              <td>
                <span className={`badge badge-${tx.type}`}>{tx.type}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ChatMessage({
  turn,
  onTabChange,
}: {
  turn: ChatTurn;
  onTabChange: (id: number, tab: "reasoning" | "transactions") => void;
}) {
  const { response } = turn;
  const totalAmount = response.meta.total_amount;
  const queryType = response.answer.query_type;

  return (
    <div className="chat-turn">
      {/* User question */}
      <div className="turn-question">
        <span className="q-label">Q</span>
        <p>{turn.question}</p>
      </div>

      {/* Answer card */}
      <div className="turn-answer">
        {/* Meta row */}
        <div className="answer-meta">
          <span className="meta-tag">{QUERY_TYPE_LABEL[queryType] ?? queryType}</span>
          <span className="meta-divider" />
          <span className="meta-text">{response.meta.total_results} result{response.meta.total_results !== 1 ? "s" : ""}</span>
          {totalAmount !== 0 && (
            <>
              <span className="meta-divider" />
              <span className="meta-text">
                Total ₹{Math.abs(totalAmount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}
              </span>
            </>
          )}
        </div>

        {/* Tabs */}
        <div className="tab-bar">
          <button
            className={`tab-btn ${turn.activeTab === "reasoning" ? "active" : ""}`}
            onClick={() => onTabChange(turn.id, "reasoning")}
          >
            Reasoning
          </button>
          <button
            className={`tab-btn ${turn.activeTab === "transactions" ? "active" : ""}`}
            onClick={() => onTabChange(turn.id, "transactions")}
          >
            Transactions
            <span className="tab-count">{response.meta.total_results}</span>
          </button>
        </div>

        {/* Tab content */}
        <div className="tab-content">
          {turn.activeTab === "reasoning" ? (
            <p className="reasoning-text">{response.answer.reasoning}</p>
          ) : (
            <TransactionTable transactions={response.transactions} />
          )}
        </div>
      </div>
    </div>
  );
}

export default function ChatPage() {
  const [history, setHistory] = useState<ChatTurn[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const navigate = useNavigate();
  const turnCounter = useRef(0);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [history, loading]);

  const handleTabChange = (id: number, tab: "reasoning" | "transactions") => {
    setHistory((prev) =>
      prev.map((t) => (t.id === id ? { ...t, activeTab: tab } : t))
    );
  };

  const handleSubmit = async () => {
    const question = input.trim();
    if (!question || loading) return;

    setInput("");
    setError("");
    setLoading(true);

    try {
      const response = await sendChatMessage(question);
      turnCounter.current += 1;
      setHistory((prev) => [
        ...prev,
        {
          id: turnCounter.current,
          question,
          response,
          activeTab: "reasoning",
        },
      ]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Request failed.");
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <div className="chat-page">
      {/* Top nav */}
      <nav className="chat-nav">
        <div className="nav-logo" onClick={() => navigate("/upload")}>
          <span className="logo-mark">⬡</span>
          <span>Finance<span className="accent">Agent</span></span>
        </div>
        <button className="btn-ghost nav-upload-btn" onClick={() => navigate("/upload")}>
          + Upload PDF
        </button>
      </nav>

      {/* Message list */}
      <div className="chat-body">
        {history.length === 0 && !loading && (
          <div className="empty-chat">
            <div className="empty-icon">◈</div>
            <p>Ask anything about your transactions</p>
            <div className="example-chips">
              {[
                "How much did I spend on food last month?",
                "Show me all debits above ₹5000",
                "What are my top 5 merchants?",
              ].map((q) => (
                <button
                  key={q}
                  className="chip"
                  onClick={() => { setInput(q); inputRef.current?.focus(); }}
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {history.map((turn) => (
          <ChatMessage key={turn.id} turn={turn} onTabChange={handleTabChange} />
        ))}

        {loading && (
          <div className="loading-turn">
            <div className="loading-dots">
              <span /><span /><span />
            </div>
          </div>
        )}

        {error && <p className="error-msg chat-error">{error}</p>}
        <div ref={bottomRef} />
      </div>

      {/* Input bar */}
      <div className="chat-input-bar">
        <div className="input-wrapper">
          <textarea
            ref={inputRef}
            className="chat-textarea"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask about your transactions… (Enter to send)"
            rows={1}
          />
          <button
            className="send-btn"
            onClick={handleSubmit}
            disabled={!input.trim() || loading}
          >
            ↑
          </button>
        </div>
        <p className="input-hint">Shift+Enter for new line</p>
      </div>
    </div>
  );
}