export type Diet = "veg" | "jain" | "eggetarian" | "nonveg";
export type Channel = "mcp" | "genie";
export type VegType = "veg" | "egg" | "nonveg";
export type OrderStatus =
  | "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";

export interface ApiError {
  code: string;
  message: string;
  next: string;
}
export interface HttpErrorEnvelope {
  detail: ApiError;
}

export interface ProfileOut {
  id: string;
  name: string;
  email: string | null;
  diet: Diet;
  allergens: string[];
  default_budget: number;
  city: string;
  address_line: string;
  lat: number;
  lng: number;
}
export interface SignupRequest {
  email: string;
  password: string;
  name?: string;
  diet?: Diet;
  allergens?: string[];
  city?: string;
  budget?: number;
  address_line?: string;
}
export interface LoginRequest {
  email: string;
  password: string;
}
export interface AuthResponse {
  token: string;
  user: ProfileOut;
}
export interface ProfileUpdate {
  name?: string | null;
  diet?: Diet | null;
  allergens?: string[] | null;
  default_budget?: number | null;
  city?: string | null;
  address_line?: string | null;
}
export interface EvalTokenPayload {
  diet?: Diet;
  allergens?: string[];
  city?: string;
  budget?: number;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number;
  open_hours: string;
  price_band: number;
  min_price: number;
  min_eta_minutes: number;
  description: string;
}
export interface RestaurantsResponse {
  restaurants: RestaurantSummary[];
  city: string;
}
export interface RestaurantInfo {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number;
  open_hours: string;
  description: string;
}
export interface MenuDish {
  id: string;
  name: string;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  allergens_known: boolean;
  price: number;
  prep_minutes: number;
  eta_minutes: number;
  rating: number;
  allowed_for_user: boolean;
  block_reason: ApiError | null;
}
export interface MenuResponse {
  restaurant: RestaurantInfo;
  dishes: MenuDish[];
}

export interface CartItem {
  dish_id: string;
  restaurant_id: string;
  name: string;
  veg_type: VegType;
  jain_friendly: boolean;
  allergens: string[];
  allergens_known: boolean;
  quantity: number;
  unit_price: number;
  line_total: number;
}
export interface CartResponse {
  items: CartItem[];
  restaurant_id: string | null;
  total: number;
  profile_budget: number;
  warnings: string[];
}
export interface CartItemRequest {
  dish_id: string;
  quantity?: number;
  chat_diet?: Diet | null;
  chat_allergens?: string[];
  chat_text?: string | null;
  hard_budget?: number | null;
}

export interface PreviewResponse {
  preview_id: string;
  preview_token: string;
  expires_in_minutes: number;
  expires_at: string;
  items: CartItem[];
  total: number;
  requires_second_confirmation: boolean;
  second_confirmation_id: string | null;
  warnings: string[];
  next: string;
}
export interface ConfirmResponse {
  confirmed: boolean;
  preview_id: string;
}
export interface PlaceOrderRequest {
  preview_id?: string | null;
  second_confirmation_id?: string | null;
}

export interface OrderItem {
  dish_id: string;
  name: string;
  unit_price: number;
  quantity: number;
}
export interface OrderEvent {
  status: OrderStatus;
  note: string;
  at: string | null;
}
export interface OrderOut {
  id: string;
  status: OrderStatus;
  restaurant_id: string;
  total: number;
  created_at: string | null;
  items: OrderItem[];
  events: OrderEvent[];
}
export interface OrdersResponse {
  orders: OrderOut[];
}

export type ChatEvent =
  | { event: "text_delta"; data: { message_id: string; delta: string } }
  | { event: "tool_call"; data: { call_id: string; name: string; arguments: Record<string, unknown>; label?: string } }
  | { event: "tool_result"; data: { call_id: string; name: string; ok: boolean; result?: unknown; error?: ApiError } }
  | { event: "cart_update"; data: CartResponse }
  | { event: "clarifying_question"; data: { question: string; reason: string } }
  | { event: "confirmation_needed"; data: PreviewResponse }
  | { event: "blocked_by_guardrail"; data: ApiError }
  | { event: "error"; data: ApiError }
  | { event: "done"; data: { message_id: string; step_count: number; usage?: { prompt_tokens: number; completion_tokens: number }; latency_ms?: number; order?: OrderOut } };

export interface ChatHistoryRecord {
  id: number;
  event: string;
  data: unknown;
}
export interface ChatHistoryResponse {
  session_id: string;
  events: ChatHistoryRecord[];
}
