import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  KeyRound,
  LogOut,
  MapPin,
  Mic,
  MicOff,
  Plus,
  Minus,
  Send,
  Share2,
  ShoppingBag,
  Sparkles,
  Store,
  Trash2,
  User as UserIcon,
  Volume2,
  VolumeX,
  XCircle,
} from "lucide-react";
import {
  api,
  CartState,
  ChatMessage,
  Dish,
  getStoredToken,
  OrderData,
  PreviewPayload,
  Restaurant,
  setStoredToken,
  streamChat,
  streamOrderStatus,
  ToolTraceItem,
  UserProfile,
} from "./api";
import { ChatMarkdown, ToolTraceChip } from "./components";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"];
const ALLERGENS = ["peanut", "tree_nut", "dairy", "egg", "soy", "gluten", "shellfish"];
const CUISINES = ["", "South Indian", "North Indian", "Biryani", "Chinese", "Street Food", "Healthy", "Desserts", "Seafood"];

function getTimeBasedPrompt(): string {
  const hr = new Date().getHours();
  if (hr < 11) return "Suggest a light veg breakfast under ₹250";
  if (hr < 16) return "Order something spicy under ₹300 that arrives in 30 minutes";
  if (hr < 19) return "Evening street food snacks under ₹200";
  return "Find a top-rated dinner dish under ₹350";
}

function GroupOrderGuestView({ shareCode }: { shareCode: string }) {
  const [data, setData] = useState<{
    title: string;
    city: string;
    expires_at?: string | null;
    cart: CartState;
    restaurants: Restaurant[];
  } | null>(null);
  const [friendName, setFriendName] = useState("Friend");
  const [selectedRest, setSelectedRest] = useState<string | null>(null);
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    try {
      const res = await api.getGroupCart(shareCode);
      setData(res);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load group cart");
    }
  };

  useEffect(() => {
    load();
  }, [shareCode]);

  const handleAdd = async (dishId: string) => {
    setError("");
    setMsg("");
    try {
      const res = await api.addToGroupCart(shareCode, dishId, friendName || "Friend", 1);
      setData((prev) => (prev ? { ...prev, cart: res.cart } : prev));
      setMsg("Added item to group cart!");
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not add item");
    }
  };

  if (!data) {
    return (
      <div className="modal-backdrop">
        <div className="modal-card">
          <h2>Group Order</h2>
          {error ? <div className="pill danger">{error}</div> : <p>Loading group cart...</p>}
        </div>
      </div>
    );
  }

  return (
    <div className="app-shell" style={{ padding: 20, maxWidth: 960, margin: "0 auto", height: "auto" }}>
      <div className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
          <div>
            <h2 style={{ margin: 0 }}>{data.title}</h2>
            <p style={{ margin: "4px 0 0", color: "var(--muted)", fontSize: 13 }}>
              {data.city} · Only dishes safe for this group are shown
              {data.expires_at ? ` · Link expires ${new Date(data.expires_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : ""}
            </p>
          </div>
          <a href="/" className="btn sm">Open Main App</a>
        </div>
        <div style={{ marginTop: 10, display: "flex", gap: 8, alignItems: "center" }}>
          <label style={{ fontSize: 13, color: "var(--muted)" }}>Your Name:</label>
          <input
            className="input"
            style={{ maxWidth: 220 }}
            value={friendName}
            onChange={(e) => setFriendName(e.target.value)}
            placeholder="Your name"
          />
        </div>
        {error && <div className="pill danger" style={{ marginTop: 8 }}>{error}</div>}
        {msg && <div className="pill ok" style={{ marginTop: 8 }}>{msg}</div>}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1.3fr 1fr", gap: 14 }}>
        <div className="panel">
          <div className="panel-header">Pick Dishes ({data.city})</div>
          <div className="panel-body">
            {data.restaurants.map((r) => (
              <div key={r.id} className="card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <div>
                    <strong>{r.name}</strong> <span style={{ fontSize: 12, color: "var(--muted)" }}>· {r.cuisine}</span>
                  </div>
                  <button
                    className="btn sm"
                    onClick={() => {
                      setSelectedRest(selectedRest === r.id ? null : r.id);
                      setDishes(r.sample_safe_dishes || []);
                    }}
                  >
                    {selectedRest === r.id ? "Hide Dishes" : "Show Safe Dishes"}
                  </button>
                </div>
                {selectedRest === r.id && (
                  <div style={{ marginTop: 8, display: "flex", flexDirection: "column", gap: 6 }}>
                    {dishes.map((d) => (
                      <div key={d.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 13 }}>
                        <span>{d.name} · ₹{d.price}</span>
                        <button className="btn sm primary" onClick={() => handleAdd(d.id)}>Add</button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">Shared Cart (₹{data.cart.total})</div>
          <div className="panel-body">
            {data.cart.is_empty ? (
              <p style={{ color: "var(--muted)", fontSize: 13 }}>No items yet — add a safe dish for the group!</p>
            ) : (
              data.cart.items.map((item) => (
                <div key={`${item.dish_id}-${item.added_by}`} className="card">
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <strong>{item.name} × {item.quantity}</strong>
                    <span>₹{item.line_total}</span>
                  </div>
                  <div style={{ fontSize: 12, color: "var(--muted)" }}>Added by {item.added_by}</div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const groupCode = useMemo(() => new URLSearchParams(window.location.search).get("group"), []);
  const approveIdParam = useMemo(() => new URLSearchParams(window.location.search).get("approve"), []);
  if (groupCode) {
    return <GroupOrderGuestView shareCode={groupCode} />;
  }

  const [token, setToken] = useState<string | null>(() => getStoredToken());
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [preferences, setPreferences] = useState<Record<string, unknown> | null>(null);

  // Auth modal state
  const [authMode, setAuthMode] = useState<"login" | "signup" | "demo">("demo");
  const [email, setEmail] = useState("samar@twiggy.dev");
  const [password, setPassword] = useState("twiggy123");
  const [name, setName] = useState("Samar");
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("Indiranagar 100ft Rd, Bengaluru");
  const [diet, setDiet] = useState<"veg" | "jain" | "eggetarian" | "nonveg">("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [budget, setBudget] = useState(500);
  const [authError, setAuthError] = useState("");

  // Catalog state
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [searchQ, setSearchQ] = useState("");
  const [cuisineFilter, setCuisineFilter] = useState("");
  const [vegFilter, setVegFilter] = useState(false);
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [activeRestaurant, setActiveRestaurant] = useState<Restaurant | null>(null);
  const [menuDishes, setMenuDishes] = useState<Dish[]>([]);
  const [menuWarning, setMenuWarning] = useState<string | null>(null);

  // Cart & Orders
  const [cart, setCart] = useState<CartState | null>(null);
  const [orders, setOrders] = useState<OrderData[]>([]);
  const [activeOrder, setActiveOrder] = useState<OrderData | null>(null);
  const [previewData, setPreviewData] = useState<PreviewPayload | null>(null);
  const [actionBanner, setActionBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [statusText, setStatusText] = useState<string>("");
  const [mobileTab, setMobileTab] = useState<"browse" | "chat" | "cart">("chat");
  const [groupShareCode, setGroupShareCode] = useState<string | null>(null);

  // Chat state
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [expandedTraces, setExpandedTraces] = useState<Record<string, boolean>>({});
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  // Voice & Modals
  const [listening, setListening] = useState(false);
  const [speakReplies, setSpeakReplies] = useState(false);
  const [showProfileModal, setShowProfileModal] = useState(false);
  const [showMcpModal, setShowMcpModal] = useState(false);
  const [scopedMcpToken, setScopedMcpToken] = useState<string | null>(null);
  const [mcpTokenNote, setMcpTokenNote] = useState<string>("");
  const [groupShareLink, setGroupShareLink] = useState<string | null>(null);
  const [approveModalId, setApproveModalId] = useState<string | null>(approveIdParam);
  const [approveDetails, setApproveDetails] = useState<{
    confirmation_id: string;
    restaurant: CartState["restaurant"];
    items: CartState["items"];
    subtotal: number;
    delivery_fee: number;
    taxes: number;
    total: number;
    eta_minutes: number;
    delivery_address: string;
    user_budget: number;
    requires_high_value_confirm: boolean;
    exceeds_user_budget: boolean;
    high_value_confirmation_id?: string | null;
    budget_override_id?: string | null;
  } | null>(null);
  const [approveError, setApproveError] = useState<string | null>(null);
  const [approveResult, setApproveResult] = useState<{
    high_value_confirmation_id?: string | null;
    budget_override_id?: string | null;
  } | null>(null);

  const sseOrderRef = useRef<EventSource | null>(null);

  const refreshAll = async () => {
    try {
      const [profRes, restRes, cartRes, ordRes, chatRes] = await Promise.all([
        api.getProfile(),
        api.searchRestaurants({ q: searchQ, cuisine: cuisineFilter, veg_only: vegFilter, only_open: onlyOpen }),
        api.getCart(),
        api.listOrders(),
        fetch("/api/chat/sessions/latest", {
          headers: { Authorization: `Bearer ${getStoredToken()}` },
        }).then((r) => r.json()),
      ]);
      setProfile(profRes.profile);
      setPreferences(profRes.preferences);
      setRestaurants(restRes.restaurants);
      setCart(cartRes);
      setOrders(ordRes.orders);
      if (ordRes.orders.length > 0) {
        setActiveOrder(ordRes.orders[0]);
      }
      if (chatRes?.messages) {
        setSessionId(chatRes.session_id);
        setMessages(chatRes.messages);
      }
    } catch {
      setStoredToken(null);
      setToken(null);
      setProfile(null);
    }
  };

  useEffect(() => {
    if (token) {
      refreshAll();
    }
  }, [token]);

  useEffect(() => {
    if (!token || !profile || !approveModalId) return;
    if (profile.is_eval) {
      setApproveDetails(null);
      setApproveError("You are using an Instant Demo (eval/MCP) session. Log in or Sign up with a web account to approve pending confirmations.");
      return;
    }
    setApproveError(null);
    api
      .getConfirmationDetails(approveModalId)
      .then((res) => {
        setApproveDetails(res);
        if (res.high_value_confirmation_id || res.budget_override_id) {
          setApproveResult({
            high_value_confirmation_id: res.high_value_confirmation_id,
            budget_override_id: res.budget_override_id,
          });
        }
      })
      .catch((err: unknown) => {
        setApproveDetails(null);
        setApproveError(err instanceof Error ? err.message : "Could not load confirmation details.");
      });
  }, [token, profile?.id, profile?.is_eval, approveModalId]);

  useEffect(() => {
    if (!token) return;
    const t = setTimeout(() => {
      api
        .searchRestaurants({ q: searchQ, cuisine: cuisineFilter, veg_only: vegFilter, only_open: onlyOpen })
        .then((r) => setRestaurants(r.restaurants))
        .catch(() => {});
    }, 200);
    return () => clearTimeout(t);
  }, [searchQ, cuisineFilter, vegFilter, onlyOpen, token]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  // Subscribe to SSE live order updates (G3) via Authorization header (no token in URL) with reconnect
  useEffect(() => {
    if (!activeOrder || !token) return;
    if (activeOrder.status === "DELIVERED" || activeOrder.status === "CANCELLED") return;

    const ac = new AbortController();
    streamOrderStatus(
      activeOrder.order_id,
      token,
      (updated) => {
        setActiveOrder(updated);
        setOrders((prev) => prev.map((o) => (o.order_id === updated.order_id ? updated : o)));
        const friendlyStatus: Record<string, string> = {
          PLACED: "has been placed",
          ACCEPTED: "was accepted by the restaurant",
          PREPARING: "is being prepared",
          OUT_FOR_DELIVERY: "is out for delivery",
          DELIVERED: "has been delivered",
          CANCELLED: "was cancelled",
        };
        const statusPhrase = friendlyStatus[updated.status] || `updated to ${updated.status.toLowerCase()}`;
        const marker = `Order **${updated.order_id}** from **${updated.restaurant_name}** ${statusPhrase}.`;
        setMessages((prev) => {
          const existingIdx = prev.findIndex(
            (m) => m.role === "assistant" && m.content.startsWith(`Order **${updated.order_id}** from `)
          );
          if (existingIdx >= 0) {
            const copy = [...prev];
            copy[existingIdx] = { ...copy[existingIdx], content: marker };
            return copy;
          }
          return [...prev, { role: "assistant", content: marker }];
        });
      },
      ac.signal
    );
    return () => ac.abort();
  }, [activeOrder?.order_id, token]);

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError("");
    try {
      let res: { token: string; profile: UserProfile };
      if (authMode === "demo") {
        res = await api.createDemoEvalUser({ diet, allergens, city, budget });
      } else if (authMode === "signup") {
        res = await api.signup({
          email,
          password,
          name,
          city,
          address,
          diet,
          allergens,
          default_budget: budget,
        });
      } else {
        res = await api.login({ email, password });
      }
      setStoredToken(res.token);
      setToken(res.token);
      setProfile(res.profile);
    } catch (err: unknown) {
      setAuthError(err instanceof Error ? err.message : "Authentication failed");
    }
  };

  const handleLogout = () => {
    sseOrderRef.current?.close();
    setStoredToken(null);
    setToken(null);
    setProfile(null);
    setMessages([]);
    setSessionId(null);
    setCart(null);
    setOrders([]);
    setActiveOrder(null);
  };

  const openMenu = async (r: Restaurant) => {
    try {
      const res = await api.getMenu(r.id);
      setActiveRestaurant(res.restaurant);
      setMenuDishes(res.dishes);
      setMenuWarning(res.warning);
    } catch (err: unknown) {
      setActionBanner({ type: "err", text: err instanceof Error ? err.message : "Failed to load menu" });
    }
  };

  const handleCartAction = async (dishId: string, qty: number, mode: "add" | "set" | "remove" = "add") => {
    setActionBanner(null);
    setPreviewData(null);
    try {
      const updated = await api.addToCart(dishId, qty, mode);
      setCart(updated);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Action blocked";
      if (msg.includes("DIFFERENT_RESTAURANT")) {
        if (window.confirm("Your cart has items from another restaurant. Replace cart with this dish?")) {
          const replaced = await api.addToCart(dishId, qty, mode, true);
          setCart(replaced);
          return;
        }
      }
      setActionBanner({ type: "err", text: msg });
    }
  };

  const handlePreviewCheckout = async () => {
    setActionBanner(null);
    try {
      const preview = await api.previewOrder();
      setPreviewData(preview);
    } catch (err: unknown) {
      setActionBanner({ type: "err", text: err instanceof Error ? err.message : "Preview failed" });
    }
  };

  const handleConfirmPlaceOrder = async () => {
    if (!previewData) return;
    try {
      // Open the dedicated Human Approval Modal instead of window.confirm for over-budget / >₹2,000
      if (previewData.requires_high_value_confirm || previewData.exceeds_user_budget) {
        setApproveModalId(previewData.confirmation_id);
        return;
      }

      const res = await api.placeOrder(previewData.confirmation_id, null, null);
      setPreviewData(null);
      setActionBanner({ type: "ok", text: res.message });
      setActiveOrder(res.order);
      setOrders((prev) => [res.order, ...prev]);
      const freshCart = await api.getCart();
      setCart(freshCart);
    } catch (err: unknown) {
      setActionBanner({ type: "err", text: err instanceof Error ? err.message : "Order failed" });
    }
  };

  const sendChat = async (textOverride?: string) => {
    const text = (textOverride ?? chatInput).trim();
    if (!text || streaming) return;
    setChatInput("");
    setStreaming(true);
    setStatusText("Sending request...");

    const userMsg: ChatMessage = { role: "user", content: text };
    const assistantMsg: ChatMessage = { role: "assistant", content: "", tool_calls: [] };
    setMessages((prev) => [...prev, userMsg, assistantMsg]);

    let accumulated = "";
    const traces: ToolTraceItem[] = [];

    try {
      await streamChat(text, sessionId, {
        onSession: (sid) => setSessionId(sid),
        onStatus: (txt) => setStatusText(txt),
        onToolCall: (trace) => {
          traces.push(trace);
          setMessages((prev) => {
            const copy = [...prev];
            copy[copy.length - 1] = { ...copy[copy.length - 1], tool_calls: [...traces] };
            return copy;
          });
        },
        onTextDelta: (chunk) => {
          accumulated += chunk;
          setMessages((prev) => {
            const copy = [...prev];
            copy[copy.length - 1] = { ...copy[copy.length - 1], content: accumulated };
            return copy;
          });
        },
        onCartUpdate: (newCart) => setCart(newCart),
        onPreview: (prevPayload) => setPreviewData(prevPayload),
        onOrderPlaced: (ord) => {
          setPreviewData(null);
          setActiveOrder(ord);
          setOrders((prev) => [ord, ...prev]);
        },
        onDone: (payload) => {
          setStatusText("");
          setMessages((prev) => {
            const copy = [...prev];
            copy[copy.length - 1] = {
              role: "assistant",
              content: payload.reply,
              tool_calls: payload.tool_calls,
            };
            return copy;
          });
          if (speakReplies && "speechSynthesis" in window) {
            window.speechSynthesis.cancel();
            const utter = new SpeechSynthesisUtterance(payload.reply);
            utter.lang = "en-IN";
            window.speechSynthesis.speak(utter);
          }
        },
        onError: (err) => {
          setStatusText("");
          setMessages((prev) => {
            const copy = [...prev];
            copy[copy.length - 1] = { role: "assistant", content: `⚠️ ${err}`, tool_calls: traces };
            return copy;
          });
        },
      });
    } catch (err: unknown) {
      setStatusText("");
      const msg = err instanceof Error ? err.message : "Failed to reach Genie";
      setMessages((prev) => {
        const copy = [...prev];
        copy[copy.length - 1] = { role: "assistant", content: `⚠️ ${msg}` };
        return copy;
      });
    } finally {
      setStreaming(false);
      setStatusText("");
    }
  };

  const toggleVoiceInput = () => {
    const Win = window as unknown as {
      SpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
        onend: () => void;
        start: () => void;
      };
      webkitSpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
        onend: () => void;
        start: () => void;
      };
    };
    const SR = Win.SpeechRecognition || Win.webkitSpeechRecognition;
    if (!SR) {
      setActionBanner({ type: "err", text: "Browser SpeechRecognition is not supported here. Use Chrome or Edge." });
      return;
    }
    const rec = new SR();
    rec.lang = "en-IN";
    rec.interimResults = false;
    setListening(true);
    rec.onresult = (ev) => {
      const transcript = ev.results[0]?.[0]?.transcript || "";
      if (transcript) sendChat(transcript);
    };
    rec.onend = () => setListening(false);
    rec.start();
  };

  const handleShareGroup = async () => {
    try {
      const res = await api.createGroupCart(`${profile?.name || "Friends"}'s Twiggy Order`);
      const url = `${window.location.origin}${res.share_path}`;
      setGroupShareCode(res.share_code);
      setGroupShareLink(url);
      navigator.clipboard?.writeText(url).catch(() => {});
    } catch (err: unknown) {
      setActionBanner({ type: "err", text: err instanceof Error ? err.message : "Failed to create group link" });
    }
  };

  if (!token || !profile) {
    return (
      <div className="modal-backdrop">
        <form className="modal-card" onSubmit={handleAuthSubmit}>
          <div className="brand">
            <div className="brand-badge">T</div>
            <div>
              <div>Twiggy Genie</div>
              <div style={{ fontSize: 12, color: "var(--muted)", fontWeight: 500 }}>
                AI Ordering Agent + Remote MCP Platform
              </div>
            </div>
          </div>

          {approveIdParam && (
            <div className="pill" style={{ background: "rgba(245,158,11,0.14)", color: "#fcd34d" }}>
              Log in with your Twiggy account to review and approve order confirmation {approveIdParam}.
            </div>
          )}

          <div style={{ display: "flex", gap: 6 }}>
            <button type="button" className={`btn sm ${authMode === "demo" ? "primary" : ""}`} onClick={() => setAuthMode("demo")}>
              Instant Demo Profile
            </button>
            <button type="button" className={`btn sm ${authMode === "login" ? "primary" : ""}`} onClick={() => setAuthMode("login")}>
              Log In
            </button>
            <button type="button" className={`btn sm ${authMode === "signup" ? "primary" : ""}`} onClick={() => setAuthMode("signup")}>
              Sign Up
            </button>
          </div>

          {authMode !== "demo" && (
            <>
              {authMode === "signup" && (
                <input className="input" placeholder="Full name" value={name} onChange={(e) => setName(e.target.value)} required />
              )}
              <input className="input" type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
              <input className="input" type="password" placeholder="Password (min 6 chars)" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </>
          )}

          {authMode !== "login" && (
            <>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <div>
                  <label style={{ fontSize: 11, color: "var(--muted)" }}>City</label>
                  <select className="select" value={city} onChange={(e) => setCity(e.target.value)}>
                    {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </div>
                <div>
                  <label style={{ fontSize: 11, color: "var(--muted)" }}>Diet</label>
                  <select className="select" value={diet} onChange={(e) => setDiet(e.target.value as typeof diet)}>
                    <option value="veg">Veg</option>
                    <option value="jain">Jain</option>
                    <option value="eggetarian">Eggetarian</option>
                    <option value="nonveg">Non-Veg</option>
                  </select>
                </div>
              </div>

              {authMode === "signup" && (
                <input className="input" placeholder="Delivery address" value={address} onChange={(e) => setAddress(e.target.value)} />
              )}

              <div>
                <label style={{ fontSize: 11, color: "var(--muted)" }}>Default Budget (₹)</label>
                <input className="input" type="number" min={50} value={budget} onChange={(e) => setBudget(Number(e.target.value))} />
              </div>

              <div>
                <label style={{ fontSize: 11, color: "var(--muted)" }}>Allergens (Strict Code Guardrail)</label>
                <div className="prompt-chips" style={{ marginTop: 4 }}>
                  {ALLERGENS.map((al) => {
                    const active = allergens.includes(al);
                    return (
                      <button
                        type="button"
                        key={al}
                        className={`chip ${active ? "pill danger" : ""}`}
                        onClick={() =>
                          setAllergens((prev) => (prev.includes(al) ? prev.filter((x) => x !== al) : [...prev, al]))
                        }
                      >
                        {active ? `✕ ${al}` : `+ ${al}`}
                      </button>
                    );
                  })}
                </div>
              </div>
            </>
          )}

          {authError && <div className="pill danger">{authError}</div>}

          <button type="submit" className="btn primary">
            {authMode === "demo" ? "Start Demo Web Session" : authMode === "signup" ? "Create Account" : "Log In"}
          </button>
        </form>
      </div>
    );
  }

  const favRest = (preferences?.favorite_restaurant as { name?: string } | undefined)?.name;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-badge">T</div>
          <span>Twiggy Genie</span>
          <span className="pill"><MapPin size={12} /> {profile.city}</span>
          <span className={`pill ${profile.diet}`}>{profile.diet.toUpperCase()}</span>
          {profile.allergens.length > 0 && (
            <span className="pill danger">No {profile.allergens.join(", ")}</span>
          )}
          <span className="pill">Budget ₹{profile.default_budget}</span>
        </div>

        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <button className="btn sm" onClick={handleShareGroup}><Share2 size={14} /> Group Order</button>
          <button
            className="btn sm"
            onClick={async () => {
              setShowMcpModal(true);
              if (profile.is_eval) {
                setScopedMcpToken(token);
                setMcpTokenNote("Instant Demo session already uses a scoped MCP/eval token (cannot self-approve via REST /approve).");
              } else {
                try {
                  const res = await api.getMcpToken();
                  setScopedMcpToken(res.mcp_token);
                  setMcpTokenNote("Scoped MCP bearer token (cannot self-approve orders over budget or ₹2,000 via REST /approve; approve via Web UI or MCP Elicitation).");
                } catch {
                  setScopedMcpToken(null);
                  setMcpTokenNote("Unable to mint scoped MCP token.");
                }
              }
            }}
          >
            <KeyRound size={14} /> MCP Endpoint
          </button>
          <button className="btn sm" onClick={() => setShowProfileModal(true)}><UserIcon size={14} /> Profile</button>
          <button className="btn sm" onClick={handleLogout}><LogOut size={14} /> Sign Out</button>
        </div>
      </header>

      {groupShareLink && (
        <div style={{ padding: "8px 20px", background: "rgba(56,189,248,0.12)", borderBottom: "1px solid var(--border)", display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 13, gap: 8, flexWrap: "wrap" }}>
          <span>
            <strong>Group Order Link (copied!):</strong>{" "}
            <a href={groupShareLink} target="_blank" rel="noreferrer" style={{ color: "var(--blue)" }}>{groupShareLink}</a>
          </span>
          <div style={{ display: "flex", gap: 6 }}>
            {groupShareCode && (
              <button
                className="btn sm"
                onClick={async () => {
                  try {
                    await api.closeGroupCart(groupShareCode);
                    setActionBanner({ type: "ok", text: "Group order link closed." });
                  } catch {
                    // ignore
                  }
                  setGroupShareLink(null);
                  setGroupShareCode(null);
                }}
              >
                Close Link
              </button>
            )}
            <button className="btn sm" onClick={() => setGroupShareLink(null)}>Hide</button>
          </div>
        </div>
      )}

      <nav className="mobile-tabs" aria-label="Workspace panels">
        <button type="button" className={`btn sm ${mobileTab === "browse" ? "primary" : ""}`} style={{ flex: 1 }} onClick={() => setMobileTab("browse")}>
          Restaurants
        </button>
        <button type="button" className={`btn sm ${mobileTab === "chat" ? "primary" : ""}`} style={{ flex: 1 }} onClick={() => setMobileTab("chat")}>
          Genie Chat
        </button>
        <button type="button" className={`btn sm ${mobileTab === "cart" ? "primary" : ""}`} style={{ flex: 1 }} onClick={() => setMobileTab("cart")}>
          Cart ({cart?.items?.length ?? 0})
        </button>
      </nav>

      <main className="main-grid">
        {/* LEFT: RESTAURANTS & MENUS */}
        <section className={`panel ${mobileTab !== "browse" ? "mobile-hidden" : ""}`}>
          <div className="panel-header">
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <Store size={16} color="var(--accent)" />
              {activeRestaurant ? activeRestaurant.name : `Restaurants in ${profile.city}`}
            </span>
            {activeRestaurant && (
              <button className="btn sm" onClick={() => setActiveRestaurant(null)}>← All Restaurants</button>
            )}
          </div>

          {!activeRestaurant ? (
            <div className="panel-body">
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <input
                  className="input"
                  placeholder="Search dish or place..."
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                />
                <select className="select" value={cuisineFilter} onChange={(e) => setCuisineFilter(e.target.value)}>
                  {CUISINES.map((c) => <option key={c} value={c}>{c || "All Cuisines"}</option>)}
                </select>
              </div>
              <div style={{ display: "flex", gap: 10, fontSize: 12, color: "var(--muted)" }}>
                <label style={{ display: "flex", alignItems: "center", gap: 5 }}>
                  <input type="checkbox" checked={vegFilter} onChange={(e) => setVegFilter(e.target.checked)} /> Veg dishes only
                </label>
                <label style={{ display: "flex", alignItems: "center", gap: 5 }}>
                  <input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} /> Open now only
                </label>
              </div>

              {restaurants.map((r) => (
                <div key={r.id} className={`card ${!r.is_open ? "closed" : ""}`}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start", gap: 8 }}>
                    <div>
                      <div style={{ fontWeight: 700, fontSize: 14 }}>
                        {r.name}
                      </div>
                      <div style={{ fontSize: 12, color: "var(--muted)" }}>
                        {r.cuisine} · ★ {r.rating} · {r.distance_km} km · ~{r.estimated_eta_minutes} mins
                      </div>
                    </div>
                    {r.is_open ? (
                      <button className="btn sm primary" onClick={() => openMenu(r)}>View Menu</button>
                    ) : (
                      <span className="pill danger">CLOSED</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="panel-body">
              {menuWarning && <div className="pill danger">{menuWarning}</div>}
              {menuDishes.map((d) => (
                <div key={d.id} className="card" style={{ opacity: d.safe_for_user ? 1 : 0.6 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start", gap: 8 }}>
                    <div>
                      <div style={{ fontWeight: 700, fontSize: 13.5 }}>
                        {d.name}
                      </div>
                      <div style={{ fontSize: 12, color: "var(--muted)" }}>
                        ₹{d.price} · {d.veg_type.toUpperCase()}
                        {d.jain_friendly ? " · JAIN" : ""} · Spice {d.spice_level}/5 · ETA {d.delivery_eta_minutes}m
                      </div>
                      {d.allergens.length > 0 && (
                        <div style={{ fontSize: 11, color: "var(--amber)", marginTop: 2 }}>
                          Allergens: {d.allergens.join(", ")}
                        </div>
                      )}
                      {!d.safe_for_user && (
                        <div style={{ fontSize: 11, color: "var(--red)", marginTop: 3 }}>
                          Blocked: {d.safety_block_reasons.join(" ")}
                        </div>
                      )}
                    </div>
                    <button
                      className="btn sm primary"
                      disabled={!activeRestaurant.is_open || !d.safe_for_user}
                      onClick={() => handleCartAction(d.id, 1, "add")}
                    >
                      Add
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* CENTER: GENIE AI CHAT */}
        <section className={`panel ${mobileTab !== "chat" ? "mobile-hidden" : ""}`}>
          <div className="panel-header">
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <Sparkles size={16} color="var(--accent)" /> Genie Assistant (Streaming Agent)
            </span>
            <button
              className="btn sm"
              aria-label={speakReplies ? "Disable voice read-aloud" : "Enable voice read-aloud"}
              title="Toggle Voice Read-Aloud"
              onClick={() => setSpeakReplies((v) => !v)}
            >
              {speakReplies ? <Volume2 size={14} /> : <VolumeX size={14} />}
              {speakReplies ? "Voice On" : "Voice Off"}
            </button>
          </div>

          <div className="chat-messages">
            {messages.length === 0 && (
              <div className="card">
                <div style={{ fontWeight: 700, marginBottom: 4 }}>
                  <Bot size={15} style={{ verticalAlign: "text-bottom", marginRight: 6 }} />
                  Namaste {profile.name}! Ready to order in {profile.city}.
                </div>
                <p style={{ margin: 0, fontSize: 13, color: "var(--muted)" }}>
                  I enforce your <strong>{profile.diet}</strong> diet
                  {profile.allergens.length > 0 ? ` and block ${profile.allergens.join(", ")}` : ""} in code, show a cart
                  preview before ordering, and ignore merchant prompt injections.
                </p>
              </div>
            )}

            {messages.map((m, i) => (
              <div key={i} className={`msg ${m.role}`}>
                {m.role === "assistant" ? (
                  m.content ? (
                    <ChatMarkdown content={m.content} />
                  ) : streaming && i === messages.length - 1 ? (
                    <span>{statusText || "Thinking..."}</span>
                  ) : null
                ) : (
                  <div>{m.content}</div>
                )}
                {m.tool_calls && m.tool_calls.length > 0 && (
                  <div className="tool-trace">
                    {m.tool_calls.map((tc, j) => {
                      const k = `${i}-${j}`;
                      return (
                        <ToolTraceChip
                          key={k}
                          trace={tc}
                          open={!!expandedTraces[k]}
                          onToggle={() => setExpandedTraces((p) => ({ ...p, [k]: !p[k] }))}
                        />
                      );
                    })}
                  </div>
                )}
              </div>
            ))}
            {streaming && statusText && <div className="status-pill">{statusText}</div>}
            {!streaming && previewData && (
              <div className="preview-inline-card">
                <div style={{ fontWeight: 700 }}>
                  Order Preview Ready · {previewData.restaurant?.name || "Cart"} · ₹{previewData.total}
                  {previewData.eta_minutes ? ` · ~${previewData.eta_minutes}m` : ""}
                </div>
                {previewData.warnings.map((w, idx) => (
                  <div key={idx} style={{ fontSize: 11.5, color: "var(--amber)" }}>{w}</div>
                ))}
                <div style={{ display: "flex", gap: 8 }}>
                  <button type="button" className="btn primary sm" onClick={handleConfirmPlaceOrder}>
                    {previewData.requires_high_value_confirm || previewData.exceeds_user_budget
                      ? "Review & Approve Order"
                      : `Confirm & Place (₹${previewData.total})`}
                  </button>
                  <button type="button" className="btn sm" onClick={() => setPreviewData(null)}>Dismiss</button>
                </div>
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          <div className="chat-composer">
            <div className="prompt-chips">
              <button className="chip" onClick={() => sendChat(getTimeBasedPrompt())}>✨ {getTimeBasedPrompt()}</button>
              <button className="chip" onClick={() => sendChat("kuch spicy veg bhej do 300 ke andar")}>🌶️ Hinglish: Spicy ≤ ₹300</button>
              {favRest && (
                <button className="chip" onClick={() => sendChat(`Order my usual from ${favRest}`)}>
                  ⭐ Usual from {favRest}
                </button>
              )}
              <button className="chip" onClick={() => sendChat("make it two")}>×2 Make it two</button>
            </div>

            <form
              style={{ display: "flex", gap: 8 }}
              onSubmit={(e) => {
                e.preventDefault();
                sendChat();
              }}
            >
              <button
                type="button"
                className={`btn ${listening ? "primary" : ""}`}
                onClick={toggleVoiceInput}
                aria-label={listening ? "Stop voice input" : "Start voice input"}
                title="Voice Order (Speech Input)"
              >
                {listening ? <MicOff size={16} /> : <Mic size={16} />}
              </button>
              <input
                className="input"
                placeholder="Ask Genie (e.g. spicy veg under ₹300 in 30m)..."
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                disabled={streaming}
              />
              <button className="btn primary" type="submit" aria-label="Send message" disabled={streaming || !chatInput.trim()}>
                <Send size={15} />
              </button>
            </form>
          </div>
        </section>

        {/* RIGHT: LIVE CART & ORDER TRACKER */}
        <section className={`panel ${mobileTab !== "cart" ? "mobile-hidden" : ""}`}>
          <div className="panel-header">
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <ShoppingBag size={16} color="var(--accent)" /> Live Cart & Orders
            </span>
            {cart && !cart.is_empty && (
              <button className="btn sm" onClick={() => api.clearCart().then(setCart)}>
                <Trash2 size={13} /> Clear
              </button>
            )}
          </div>

          <div className="panel-body">
            {actionBanner && (
              <div className={`pill ${actionBanner.type === "err" ? "danger" : "ok"}`} style={{ borderRadius: 9, padding: "8px 10px" }}>
                {actionBanner.type === "err" ? <AlertTriangle size={14} /> : <CheckCircle2 size={14} />}
                <span>{actionBanner.text}</span>
              </div>
            )}

            {/* Live Cart */}
            {!cart || cart.is_empty ? (
              <div className="card" style={{ color: "var(--muted)", fontSize: 13 }}>
                Your cart is empty. Ask Genie or pick safe dishes from the restaurant menu!
              </div>
            ) : (
              <div className="card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                  <strong>{cart.restaurant?.name}</strong>
                  <span className="pill"><Clock size={11} /> {cart.eta_minutes} min</span>
                </div>

                {cart.items.map((item) => (
                  <div key={`${item.dish_id}-${item.added_by}`} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "6px 0", borderBottom: "1px solid var(--border)", fontSize: 13 }}>
                    <div>
                      <div>{item.name}</div>
                      <div style={{ fontSize: 11, color: "var(--muted)" }}>
                        ₹{item.unit_price} each {item.added_by !== "self" ? `· by ${item.added_by}` : ""}
                      </div>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                      <button
                        className="btn sm"
                        aria-label={`Decrease quantity of ${item.name}`}
                        onClick={() =>
                          handleCartAction(item.dish_id, item.quantity - 1, item.quantity <= 1 ? "remove" : "set")
                        }
                      >
                        <Minus size={12} />
                      </button>
                      <span>{item.quantity}</span>
                      <button
                        className="btn sm"
                        aria-label={`Increase quantity of ${item.name}`}
                        onClick={() => handleCartAction(item.dish_id, 1, "add")}
                      >
                        <Plus size={12} />
                      </button>
                    </div>
                  </div>
                ))}

                <div style={{ marginTop: 10, fontSize: 12.5, display: "flex", flexDirection: "column", gap: 4 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", color: "var(--muted)" }}>
                    <span>Subtotal</span><span>₹{cart.subtotal}</span>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", color: "var(--muted)" }}>
                    <span>Delivery + Taxes</span><span>₹{cart.delivery_fee + cart.taxes}</span>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700, fontSize: 14, marginTop: 4 }}>
                    <span>Total</span><span>₹{cart.total}</span>
                  </div>
                </div>

                {cart.exceeds_user_budget && (
                  <div className="pill warn" style={{ marginTop: 8 }}>
                    Exceeds your default budget of ₹{cart.user_budget}
                  </div>
                )}
                {cart.requires_high_value_confirm && (
                  <div className="pill danger" style={{ marginTop: 8 }}>
                    High-value order above ₹2,000 — requires explicit reconfirmation
                  </div>
                )}

                {!previewData ? (
                  <button className="btn primary" style={{ width: "100%", marginTop: 10 }} onClick={handlePreviewCheckout}>
                    Preview Order
                  </button>
                ) : (
                  <div style={{ marginTop: 10, padding: 10, borderRadius: 9, border: "1px solid var(--accent)", background: "rgba(255,87,34,0.08)" }}>
                    <div style={{ fontSize: 12.5, fontWeight: 700 }}>
                      Ready to place · ₹{previewData.total}
                      {previewData.eta_minutes ? ` · ~${previewData.eta_minutes} mins` : ""}
                    </div>
                    <div style={{ fontSize: 11.5, color: "var(--muted)", marginTop: 2 }}>
                      Delivering to: {profile.address}
                    </div>
                    {previewData.warnings.map((w, idx) => (
                      <div key={idx} style={{ fontSize: 11.5, color: "var(--amber)", marginTop: 4 }}>{w}</div>
                    ))}
                    <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                      <button className="btn primary sm" style={{ flex: 1 }} onClick={handleConfirmPlaceOrder}>
                        Confirm & Place (₹{previewData.total})
                      </button>
                      <button className="btn sm" onClick={() => setPreviewData(null)}>Cancel</button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Live Order Tracker */}
            {activeOrder && (
              <div className="card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 13 }}>{activeOrder.order_id} · {activeOrder.restaurant_name}</div>
                    <div style={{ fontSize: 11.5, color: "var(--muted)" }}>
                      ₹{activeOrder.total} · {activeOrder.delivery_address}
                    </div>
                  </div>
                  <span className={`pill ${activeOrder.status === "CANCELLED" ? "danger" : activeOrder.status === "DELIVERED" ? "ok" : "warn"}`}>
                    {activeOrder.status}
                  </span>
                </div>

                {activeOrder.status !== "CANCELLED" ? (
                  <div className="stepper">
                    {activeOrder.timeline.map((step) => (
                      <div key={step.stage} className={`step-node ${step.current ? "active" : step.completed ? "done" : ""}`}>
                        {step.stage.replaceAll("_", " ")}
                      </div>
                    ))}
                  </div>
                ) : (
                  <div style={{ fontSize: 12, color: "var(--red)", marginTop: 8 }}>Order cancelled.</div>
                )}

                {activeOrder.can_cancel && (
                  <button
                    className="btn sm"
                    style={{ marginTop: 10 }}
                    onClick={() => api.cancelOrder(activeOrder.order_id).then((r) => setActiveOrder(r.order))}
                  >
                    <XCircle size={13} /> Cancel Order
                  </button>
                )}
              </div>
            )}

            {orders.length > 1 && (
              <div>
                <div style={{ fontSize: 12, fontWeight: 700, color: "var(--muted)", marginBottom: 6 }}>Recent Orders</div>
                {orders.slice(1, 5).map((o) => (
                  <div
                    key={o.order_id}
                    className="card"
                    style={{ marginBottom: 6, cursor: "pointer", padding: 9 }}
                    onClick={() => setActiveOrder(o)}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5 }}>
                      <strong>{o.restaurant_name}</strong>
                      <span>{o.status} · ₹{o.total}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      </main>

      {/* PROFILE EDIT MODAL */}
      {showProfileModal && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <h3 style={{ margin: 0 }}>Edit Profile & Safety Guardrails</h3>
            <label style={{ fontSize: 12, color: "var(--muted)" }}>City</label>
            <select
              className="select"
              value={profile.city}
              onChange={(e) => setProfile({ ...profile, city: e.target.value })}
            >
              {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <label style={{ fontSize: 12, color: "var(--muted)" }}>Address</label>
            <input
              className="input"
              value={profile.address}
              onChange={(e) => setProfile({ ...profile, address: e.target.value })}
            />
            <label style={{ fontSize: 12, color: "var(--muted)" }}>Diet</label>
            <select
              className="select"
              value={profile.diet}
              onChange={(e) => setProfile({ ...profile, diet: e.target.value as UserProfile["diet"] })}
            >
              <option value="veg">Veg</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-Veg</option>
            </select>
            <label style={{ fontSize: 12, color: "var(--muted)" }}>Default Budget (₹)</label>
            <input
              className="input"
              type="number"
              value={profile.default_budget}
              onChange={(e) => setProfile({ ...profile, default_budget: Number(e.target.value) })}
            />
            <label style={{ fontSize: 12, color: "var(--muted)" }}>Allergens</label>
            <div className="prompt-chips">
              {ALLERGENS.map((al) => {
                const active = profile.allergens.includes(al);
                return (
                  <button
                    type="button"
                    key={al}
                    className={`chip ${active ? "pill danger" : ""}`}
                    onClick={() =>
                      setProfile({
                        ...profile,
                        allergens: active ? profile.allergens.filter((x) => x !== al) : [...profile.allergens, al],
                      })
                    }
                  >
                    {active ? `✕ ${al}` : `+ ${al}`}
                  </button>
                );
              })}
            </div>
            <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
              <button
                className="btn primary"
                onClick={async () => {
                  const res = await api.updateProfile(profile);
                  setProfile(res.profile);
                  setShowProfileModal(false);
                  refreshAll();
                }}
              >
                Save Changes
              </button>
              <button className="btn" onClick={() => setShowProfileModal(false)}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      {/* MCP INSPECTOR / CLIENT CONFIG MODAL */}
      {showMcpModal && (
        <div className="modal-backdrop">
          <div className="modal-card" style={{ maxWidth: 560 }}>
            <h3 style={{ margin: 0 }}>Remote MCP Server Connection</h3>
            <p style={{ margin: 0, fontSize: 13, color: "var(--muted)" }}>
              Connect Claude Desktop, Cursor, or MCP Inspector over Streamable HTTP using your per-user scoped MCP Bearer token:
            </p>
            {mcpTokenNote && (
              <div style={{ fontSize: 12, color: "var(--amber)", background: "rgba(245,158,11,0.1)", padding: "8px 10px", borderRadius: 8 }}>
                {mcpTokenNote}
              </div>
            )}
            <pre style={{ background: "var(--bg)", padding: 12, borderRadius: 9, fontSize: 11.5, overflowX: "auto", border: "1px solid var(--border)" }}>
{JSON.stringify(
  {
    mcpServers: {
      twiggy: {
        url: `${window.location.origin}/mcp`,
        headers: {
          Authorization: `Bearer ${scopedMcpToken || "LOADING_MCP_TOKEN"}`,
        },
      },
    },
  },
  null,
  2
)}
            </pre>
            <div style={{ display: "flex", gap: 8 }}>
              <button
                className="btn primary"
                disabled={!scopedMcpToken}
                onClick={() => {
                  if (scopedMcpToken) navigator.clipboard?.writeText(scopedMcpToken);
                }}
              >
                Copy MCP Token
              </button>
              <button className="btn" onClick={() => setShowMcpModal(false)}>Close</button>
            </div>
          </div>
        </div>
      )}

      {/* HUMAN WEB APPROVAL MODAL (/?approve=...) */}
      {approveModalId && (
        <div className="modal-backdrop">
          <div className="modal-card" style={{ maxWidth: 520 }}>
            <h3 style={{ margin: 0 }}>Human Order Approval Required</h3>
            <div style={{ fontSize: 12, color: "var(--muted)" }}>Confirmation ID: <code>{approveModalId}</code></div>

            {approveError && <div className="pill danger">{approveError}</div>}

            {approveDetails && (
              <>
                <div className="card" style={{ padding: 12 }}>
                  <div style={{ fontWeight: 700, marginBottom: 6 }}>{approveDetails.restaurant?.name}</div>
                  {approveDetails.items.map((it) => (
                    <div key={`${it.dish_id}-${it.added_by}`} style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                      <span>{it.name} × {it.quantity}</span>
                      <span>₹{it.line_total}</span>
                    </div>
                  ))}
                  <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "8px 0" }} />
                  <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700 }}>
                    <span>Total (incl. fees & tax)</span>
                    <span>₹{approveDetails.total}</span>
                  </div>
                  <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 4 }}>
                    Delivery to: {approveDetails.delivery_address} · ETA ~{approveDetails.eta_minutes} mins
                  </div>
                </div>

                {(approveDetails.requires_high_value_confirm || approveDetails.exceeds_user_budget) && (
                  <div className="pill danger" style={{ justifyContent: "flex-start" }}>
                    Warning:{" "}
                    {[
                      approveDetails.requires_high_value_confirm ? "Order exceeds ₹2,000" : "",
                      approveDetails.exceeds_user_budget ? `Order exceeds ₹${approveDetails.user_budget} budget` : "",
                    ]
                      .filter(Boolean)
                      .join(" & ")}
                  </div>
                )}

                {!approveResult ? (
                  <div style={{ display: "flex", gap: 8 }}>
                    <button
                      className="btn primary"
                      onClick={async () => {
                        try {
                          const res = await api.approveConfirmation(
                            approveDetails.confirmation_id,
                            approveDetails.requires_high_value_confirm,
                            approveDetails.exceeds_user_budget
                          );
                          setApproveResult({
                            high_value_confirmation_id: res.high_value_confirmation_id,
                            budget_override_id: res.budget_override_id,
                          });
                        } catch (err: unknown) {
                          setApproveError(err instanceof Error ? err.message : "Approval failed.");
                        }
                      }}
                    >
                      Approve & Issue Second Confirmation
                    </button>
                    <button
                      className="btn"
                      onClick={() => {
                        setApproveModalId(null);
                        window.history.replaceState({}, "", "/");
                      }}
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    <div className="pill" style={{ background: "rgba(34,197,94,0.14)", color: "#86efac" }}>
                      Human approval recorded! Pass these second confirmation ID(s) to place_order in MCP or place below:
                    </div>
                    <pre style={{ background: "var(--bg)", padding: 10, borderRadius: 8, fontSize: 12, overflowX: "auto", border: "1px solid var(--border)" }}>
{JSON.stringify(
  {
    confirmation_id: approveDetails.confirmation_id,
    ...(approveResult.high_value_confirmation_id ? { high_value_confirmation_id: approveResult.high_value_confirmation_id } : {}),
    ...(approveResult.budget_override_id ? { budget_override_id: approveResult.budget_override_id } : {}),
  },
  null,
  2
)}
                    </pre>
                    <div style={{ display: "flex", gap: 8 }}>
                      <button
                        className="btn primary"
                        onClick={async () => {
                          try {
                            const placed = await api.placeOrder(
                              approveDetails.confirmation_id,
                              approveResult.high_value_confirmation_id,
                              approveResult.budget_override_id
                            );
                            setActionBanner({ type: "ok", text: placed.message });
                            setActiveOrder(placed.order);
                            setOrders((prev) => [placed.order, ...prev]);
                            setCart(await api.getCart());
                            setApproveModalId(null);
                            window.history.replaceState({}, "", "/");
                          } catch (err: unknown) {
                            setApproveError(err instanceof Error ? err.message : "Order placement failed.");
                          }
                        }}
                      >
                        Place Order Now
                      </button>
                      <button
                        className="btn"
                        onClick={() => {
                          setApproveModalId(null);
                          window.history.replaceState({}, "", "/");
                        }}
                      >
                        Done (Close)
                      </button>
                    </div>
                  </div>
                )}
              </>
            )}

            {!approveDetails && (
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  className="btn"
                  onClick={() => {
                    setApproveModalId(null);
                    window.history.replaceState({}, "", "/");
                  }}
                >
                  Close
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
