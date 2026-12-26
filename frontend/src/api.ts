export interface UserProfile {
  id: string;
  email: string;
  name: string;
  address: string;
  city: string;
  lat: number;
  lng: number;
  diet: "veg" | "jain" | "eggetarian" | "nonveg";
  allergens: string[];
  default_budget: number;
  is_eval?: boolean;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  delivery_eta_minutes: number;
  rating: number;
  safe_for_user: boolean;
  safety_block_reasons: string[];
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  injection_flagged?: boolean;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km: number;
  travel_minutes: number;
  estimated_eta_minutes: number;
  matching_safe_dishes_count?: number;
  sample_safe_dishes?: Dish[];
}

export interface CartItem {
  cart_item_id: number;
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  prep_minutes: number;
  added_by: string;
  safe_for_user: boolean;
  safety_block_reasons: string[];
}

export interface CartState {
  ok: boolean;
  is_empty: boolean;
  restaurant: {
    id: string;
    name: string;
    city: string;
    is_open: boolean;
    distance_km: number;
    travel_minutes: number;
  } | null;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total: number;
  eta_minutes: number;
  delivery_address?: string;
  user_budget: number;
  exceeds_user_budget: boolean;
  requires_high_value_confirm: boolean;
}

export interface OrderTimelineStep {
  stage: string;
  completed: boolean;
  current: boolean;
  eta_offset_seconds: number;
}

export interface OrderData {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total: number;
  eta_minutes: number;
  eta_remaining_minutes: number;
  delivery_address: string;
  status: string;
  can_cancel: boolean;
  placed_at: string;
  cancelled_at?: string | null;
  timeline: OrderTimelineStep[];
}

export interface ToolTraceItem {
  tool: string;
  arguments: Record<string, unknown>;
  result: Record<string, unknown>;
  duration_ms: number;
  blocked?: boolean;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  tool_calls?: ToolTraceItem[];
  timestamp?: string;
}

const TOKEN_KEY = "twiggy_genie_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function apiFetch<T>(path: string, opts: RequestInit = {}, token?: string | null): Promise<T> {
  const auth = token ?? getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(opts.headers as Record<string, string> | undefined),
  };
  if (auth) {
    headers["Authorization"] = `Bearer ${auth}`;
  }
  const res = await fetch(path, { ...opts, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data?.detail || data?.error || `HTTP ${res.status}`;
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return data as T;
}

export const api = {
  signup: (payload: {
    email: string;
    password: string;
    name: string;
    city: string;
    address: string;
    diet: string;
    allergens: string[];
    default_budget: number;
  }) => apiFetch<{ token: string; profile: UserProfile }>("/api/auth/signup", {
    method: "POST",
    body: JSON.stringify(payload),
  }),

  login: (payload: { email: string; password: string }) =>
    apiFetch<{ token: string; profile: UserProfile }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createDemoEvalUser: (profile: {
    diet: string;
    allergens: string[];
    city: string;
    budget: number;
  }) =>
    apiFetch<{ token: string; profile: UserProfile }>("/api/auth/demo", {
      method: "POST",
      body: JSON.stringify(profile),
    }),

  getProfile: () => apiFetch<{ profile: UserProfile; preferences: Record<string, unknown> }>("/api/profile"),

  updateProfile: (payload: Partial<UserProfile>) =>
    apiFetch<{ profile: UserProfile }>("/api/profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  searchRestaurants: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return apiFetch<{ restaurants: Restaurant[]; closed_matches: Restaurant[]; total_matches: number }>(
      `/api/restaurants?${qs.toString()}`
    );
  },

  getMenu: (restaurantId: string) =>
    apiFetch<{ restaurant: Restaurant; warning: string | null; dishes: Dish[] }>(
      `/api/restaurants/${encodeURIComponent(restaurantId)}/menu`
    ),

  getCart: () => apiFetch<CartState>("/api/cart"),

  addToCart: (dish_id: string, quantity = 1, mode: "add" | "set" | "remove" = "add", replace = false) =>
    apiFetch<CartState>("/api/cart/items", {
      method: "POST",
      body: JSON.stringify({
        dish_id,
        quantity,
        mode,
        replace_cart_if_different_restaurant: replace,
      }),
    }),

  clearCart: () => apiFetch<CartState>("/api/cart", { method: "DELETE" }),

  previewOrder: () =>
    apiFetch<{
      confirmation_id: string;
      total: number;
      exceeds_user_budget: boolean;
      requires_high_value_confirm: boolean;
      warnings: string[];
    }>("/api/orders/preview", { method: "POST" }),

  getMcpToken: () =>
    apiFetch<{ ok: boolean; mcp_token: string; token_use: string }>("/api/auth/mcp-token", {
      method: "POST",
    }),

  getConfirmationDetails: (confirmationId: string) =>
    apiFetch<{
      ok: boolean;
      confirmation_id: string;
      expires_at: string;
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
      high_value_approved: boolean;
      high_value_confirmation_id?: string | null;
      exceeds_user_budget: boolean;
      budget_override_approved: boolean;
      budget_override_id?: string | null;
    }>(`/api/orders/confirmations/${encodeURIComponent(confirmationId)}`),

  approveConfirmation: (confirmationId: string, approve_high_value: boolean, approve_budget_override: boolean) =>
    apiFetch<{
      ok: boolean;
      confirmation_id: string;
      high_value_confirmation_id?: string | null;
      budget_override_id?: string | null;
    }>(`/api/orders/confirmations/${encodeURIComponent(confirmationId)}/approve`, {
      method: "POST",
      body: JSON.stringify({ approve_high_value, approve_budget_override }),
    }),

  placeOrder: (
    confirmation_id: string,
    high_value_confirmation_id?: string | null,
    budget_override_id?: string | null
  ) =>
    apiFetch<{ ok: boolean; order: OrderData; message: string }>("/api/orders", {
      method: "POST",
      body: JSON.stringify({ confirmation_id, high_value_confirmation_id, budget_override_id }),
    }),

  listOrders: () => apiFetch<{ orders: OrderData[] }>("/api/orders"),

  cancelOrder: (orderId: string) =>
    apiFetch<{ ok: boolean; order: OrderData; message: string }>(`/api/orders/${encodeURIComponent(orderId)}/cancel`, {
      method: "POST",
    }),

  createGroupCart: (title = "Friends Food Order") =>
    apiFetch<{ share_code: string; share_path: string; title: string; expires_at?: string }>("/api/group-cart", {
      method: "POST",
      body: JSON.stringify({ title }),
    }),

  closeGroupCart: (shareCode: string) =>
    apiFetch<{ ok: boolean; share_code: string; is_active: boolean }>(
      `/api/group-cart/${encodeURIComponent(shareCode)}/close`,
      { method: "POST" }
    ),

  getGroupCart: (shareCode: string) =>
    apiFetch<{
      share_code: string;
      title: string;
      city: string;
      expires_at?: string | null;
      cart: CartState;
      restaurants: Restaurant[];
    }>(`/api/group-cart/${encodeURIComponent(shareCode)}`),

  addToGroupCart: (shareCode: string, dish_id: string, friend_name: string, quantity = 1) =>
    apiFetch<{ ok: boolean; cart: CartState }>(`/api/group-cart/${encodeURIComponent(shareCode)}/items`, {
      method: "POST",
      body: JSON.stringify({ dish_id, friend_name, quantity }),
    }),
};

export interface PreviewPayload {
  confirmation_id: string;
  total: number;
  eta_minutes?: number;
  subtotal?: number;
  delivery_fee?: number;
  taxes?: number;
  restaurant?: CartState["restaurant"];
  exceeds_user_budget: boolean;
  requires_high_value_confirm: boolean;
  warnings: string[];
}

export interface ChatStreamHandlers {
  onSession?: (sessionId: string) => void;
  onStatus?: (text: string) => void;
  onToolCall?: (trace: ToolTraceItem) => void;
  onTextDelta?: (chunk: string) => void;
  onCartUpdate?: (cart: CartState) => void;
  onPreview?: (preview: PreviewPayload) => void;
  onOrderPlaced?: (order: OrderData) => void;
  onDone?: (payload: { reply: string; tool_calls: ToolTraceItem[]; session_id: string }) => void;
  onError?: (err: string) => void;
}

export async function streamChat(
  message: string,
  sessionId: string | null,
  handlers: ChatStreamHandlers
) {
  const token = getStoredToken();
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ message, session_id: sessionId }),
  });

  if (!res.ok || !res.body) {
    const errText = await res.text();
    throw new Error(errText || `HTTP ${res.status}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";

    for (const block of blocks) {
      let eventType = "message";
      let dataStr = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) eventType = line.slice(6).trim();
        else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
      }
      if (!dataStr) continue;
      const payload = JSON.parse(dataStr);
      if (eventType === "session") handlers.onSession?.(payload.session_id);
      else if (eventType === "status") handlers.onStatus?.(payload.text ?? "");
      else if (eventType === "tool_call") handlers.onToolCall?.(payload);
      else if (eventType === "delta") handlers.onTextDelta?.(payload.text ?? "");
      else if (eventType === "cart") handlers.onCartUpdate?.(payload);
      else if (eventType === "preview") handlers.onPreview?.(payload);
      else if (eventType === "order_placed") handlers.onOrderPlaced?.(payload);
      else if (eventType === "done") handlers.onDone?.(payload);
      else if (eventType === "error") handlers.onError?.(payload.error ?? "Unknown error");
    }
  }
}

export async function streamOrderStatus(
  orderId: string,
  token: string,
  onStatus: (order: OrderData) => void,
  signal: AbortSignal
) {
  let attempt = 0;
  while (!signal.aborted && attempt < 6) {
    try {
      const res = await fetch(`/api/orders/${encodeURIComponent(orderId)}/stream`, {
        headers: { Authorization: `Bearer ${token}` },
        signal,
      });
      if (!res.ok || !res.body) {
        throw new Error(`HTTP ${res.status}`);
      }
      attempt = 0;
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let finished = false;
      while (!signal.aborted) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop() ?? "";
        for (const block of blocks) {
          let eventType = "message";
          let dataStr = "";
          for (const line of block.split("\n")) {
            if (line.startsWith("event:")) eventType = line.slice(6).trim();
            else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
          }
          if (!dataStr || eventType !== "status") continue;
          const ord: OrderData = JSON.parse(dataStr);
          onStatus(ord);
          if (ord.status === "DELIVERED" || ord.status === "CANCELLED") {
            finished = true;
            return;
          }
        }
      }
      if (finished || signal.aborted) return;
    } catch {
      if (signal.aborted) return;
    }
    attempt += 1;
    await new Promise((r) => setTimeout(r, Math.min(8000, 1000 * attempt)));
  }
}
