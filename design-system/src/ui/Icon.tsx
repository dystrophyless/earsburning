import { HugeiconsIcon } from "@hugeicons/react";
import {
  Alert02Icon,
  Radar01Icon,
  UserCircleIcon,
  ThumbsUpIcon,
  Idea01Icon,
  ArrowDown01Icon,
  ArrowLeft01Icon,
  Cancel01Icon,
  CheckmarkCircle02Icon,
  Clock01Icon,
  ComputerIcon,
  HelpCircleIcon,
  InformationCircleIcon,
  LinkSquare02Icon,
  Menu01Icon,
  Moon02Icon,
  RefreshIcon,
  Search01Icon,
  Settings01Icon,
  SquareLock02Icon,
  Sun03Icon,
  Tick02Icon,
  UnfoldMoreIcon,
  Archive01Icon,
  Comment01Icon,
  PencilEdit02Icon,
  Sorting01Icon,
} from "@hugeicons/core-free-icons";

/** The icon set the system uses: Hugeicons free (MIT), 1.5 px stroke. */
export const icons = {
  alert: Alert02Icon,
  relevance: Radar01Icon,
  author: UserCircleIcon,
  votes: ThumbsUpIcon,
  intent: Idea01Icon,
  back: ArrowLeft01Icon,
  chevronDown: ArrowDown01Icon,
  close: Cancel01Icon,
  closeConversation: Archive01Icon,
  comment: Comment01Icon,
  draft: PencilEdit02Icon,
  sort: Sorting01Icon,
  clock: Clock01Icon,
  check: Tick02Icon,
  external: LinkSquare02Icon,
  help: HelpCircleIcon,
  info: InformationCircleIcon,
  lock: SquareLock02Icon,
  menu: Menu01Icon,
  posted: CheckmarkCircle02Icon,
  refresh: RefreshIcon,
  search: Search01Icon,
  settings: Settings01Icon,
  switcher: UnfoldMoreIcon,
  themeDark: Moon02Icon,
  themeLight: Sun03Icon,
  themeSystem: ComputerIcon,
} as const;

export type IconName = keyof typeof icons;

export function Icon({ name, size = 16 }: { name: IconName; size?: 12 | 16 | 20 | 24 }) {
  return <HugeiconsIcon icon={icons[name]} size={size} strokeWidth={1.5} aria-hidden="true" focusable="false" />;
}
