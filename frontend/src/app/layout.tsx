import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "Project Command Center",
  description: "Personal project inventory and status dashboard",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var t=localStorage.getItem('pcc_theme');if(t==='light'||t==='dark'){var r=document.documentElement;r.classList.remove('dark','light');r.classList.add(t);r.style.colorScheme=t;}}catch(e){}})();`,
          }}
        />
      </head>
      <body className="bg-zinc-950 text-zinc-100 antialiased transition-colors duration-150">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
