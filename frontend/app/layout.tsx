import type { Metadata } from "next";
import localFont from "next/font/local";
import "@/styles/tokens.css";
import "./globals.css";
import "./redesign.css";
import "@/styles/components.css";
import "@/styles/experience-workspaces.css";
import WorkspaceNavigation from "@/components/WorkspaceNavigation";
import Nav from "@/components/Nav";
import PublicChrome from "@/components/PublicChrome";
import SystemNotice from "@/components/SystemNotice";

const vazirmatn = localFont({
  src: "./fonts/vazirmatn-arabic-wght-normal.woff2",
  variable: "--font-persian",
  display: "swap",
  weight: "100 900",
  preload: true,
});

const inter = localFont({
  src: "./fonts/inter-latin-wght-normal.woff2",
  variable: "--font-latin",
  display: "swap",
  weight: "100 900",
  preload: false,
});

const themeInitScript = `var t;try{t=localStorage.getItem("pa-theme");}catch(e){}if(t!=="light"&&t!=="dark"){t=window.matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";}document.documentElement.dataset.theme=t;`;

export const metadata: Metadata = {
  title: "اطلس روان‌شناسی",
  description: "پلتفرم تعاملی یادگیری روان‌شناسی برای دانشجویان."
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html
      lang="fa"
      dir="rtl"
      data-theme="light"
      className={`${vazirmatn.variable} ${inter.variable}`}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body>
        <PublicChrome><Nav /></PublicChrome>
        <PublicChrome><SystemNotice /></PublicChrome>
        <div id="main-content" tabIndex={-1}>{children}</div>
        <PublicChrome><WorkspaceNavigation /></PublicChrome>
        <PublicChrome><footer className="footer">
          <div className="shell">
            اطلس روان‌شناسی یک پلتفرم آموزشی است و برای تشخیص پزشکی یا درمان طراحی نشده است.
          </div>
        </footer></PublicChrome>
      </body>
    </html>
  );
}
