import {
  AlertTriangle,
  ArrowDown,
  ArrowDownUp,
  ArrowLeftRight,
  ArrowRight,
  ArrowUpDown,
  Building2,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clapperboard,
  ClipboardCheck,
  Cloud,
  CreditCard,
  FileSearch,
  FileText,
  Flag,
  Globe,
  KeyRound,
  Laptop,
  Layers,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  MessageSquareText,
  Package,
  Pause,
  PenTool,
  Play,
  Radar,
  Rocket,
  RotateCcw,
  Server,
  ShieldAlert,
  ShieldCheck,
  ShoppingBag,
  SlidersHorizontal,
  Sparkles,
  Store,
  TrendingUp,
  Unlock,
  User,
  Users,
  Video,
  Wrench,
  X,
} from "lucide-react";

const ICONS = {
  "alert-triangle": AlertTriangle,
  "arrow-down": ArrowDown,
  "arrow-down-up": ArrowDownUp,
  "arrow-left-right": ArrowLeftRight,
  "arrow-right": ArrowRight,
  "arrow-up-down": ArrowUpDown,
  "building-2": Building2,
  check: Check,
  "check-circle": CheckCircle2,
  "chevron-down": ChevronDown,
  "chevron-left": ChevronLeft,
  "chevron-right": ChevronRight,
  clapperboard: Clapperboard,
  "clipboard-check": ClipboardCheck,
  cloud: Cloud,
  "credit-card": CreditCard,
  "file-search": FileSearch,
  "file-text": FileText,
  flag: Flag,
  globe: Globe,
  "key-round": KeyRound,
  laptop: Laptop,
  layers: Layers,
  "layout-dashboard": LayoutDashboard,
  lock: Lock,
  "log-out": LogOut,
  menu: Menu,
  "message-square-text": MessageSquareText,
  package: Package,
  pause: Pause,
  "pen-tool": PenTool,
  play: Play,
  radar: Radar,
  rocket: Rocket,
  "rotate-ccw": RotateCcw,
  server: Server,
  "shield-alert": ShieldAlert,
  "shield-check": ShieldCheck,
  "shopping-bag": ShoppingBag,
  sliders: SlidersHorizontal,
  sparkles: Sparkles,
  store: Store,
  "trending-up": TrendingUp,
  unlock: Unlock,
  user: User,
  users: Users,
  video: Video,
  wrench: Wrench,
  x: X,
} as const;

export type AppIconName = keyof typeof ICONS;
export type AppIconSize = 12 | 13 | 14 | 16 | 18 | 20 | 22;

interface AppIconProps {
  name: AppIconName;
  size?: AppIconSize;
  className?: string;
}

export function AppIcon({ name, size = 16, className }: AppIconProps) {
  const Icon = ICONS[name];
  return (
    <Icon
      size={size}
      strokeWidth={1.75}
      aria-hidden="true"
      className={className}
    />
  );
}
