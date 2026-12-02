"use client";

import {useEffect,useState} from "react";
import {usePathname} from "next/navigation";
import {publicFetch} from "@/lib/api";

export type Notice = {kind:"none"|"info"|"maintenance";message:string};
export const noticeLabels:Record<Notice["kind"],string> = {
  none:"غیرفعال",info:"اطلاعیه",maintenance:"پیام نگهداری"
};

export function NoticePresentation({notice}:{notice:Notice}){
  if((notice.kind!=="info"&&notice.kind!=="maintenance")||!notice.message)return null;
  return <aside className="card stack" aria-label={noticeLabels[notice.kind]} dir="rtl"
    style={{overflowWrap:"anywhere"}}>
    <strong>{noticeLabels[notice.kind]}</strong>
    <p style={{margin:0}}>{notice.message}</p>
  </aside>;
}

function NoticeLoader(){
  const [notice,setNotice]=useState<Notice>();
  useEffect(()=>{
    let active=true;
    void publicFetch<Notice>("/system-notice/").then(value=>{
      if(active)setNotice(value);
    }).catch(()=>{if(active)setNotice(undefined);});
    return()=>{active=false;};
  },[]);
  if(!notice||notice.kind==="none")return null;
  return <div className="shell" role="status" aria-live="polite">
    <NoticePresentation notice={notice}/>
  </div>;
}

export default function SystemNotice(){
  // Fresh request on navigation; no persisted message, auth token or stale
  // fallback. An unavailable notice must not interrupt educational readers.
  const path=usePathname();
  return <NoticeLoader key={path}/>;
}
