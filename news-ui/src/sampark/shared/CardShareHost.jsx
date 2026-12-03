import React,{useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import ArticleShareDialog from './ArticleShareDialog.jsx';
import {CARD_SHARE_REQUEST,canShareArticle} from './cardShare.js';

export default function CardShareHost() {
  const [request,setRequest]=useState(null);
  const sequence=useRef(0);
  useEffect(()=>{
    const open=e=>{
      const item=e.detail?.item;
      if(!canShareArticle(item))return;
      // Avoid opening a second sharing dialog over an existing dossier.
      if(document.querySelector('dialog[data-techaxis-share][open], .modal.dossier'))return;
      const returnFocus=e.detail?.returnFocus;
      if(returnFocus?.isConnected)returnFocus.focus();
      setRequest({item,sequence:++sequence.current});
    };
    window.addEventListener(CARD_SHARE_REQUEST,open);
    return ()=>window.removeEventListener(CARD_SHARE_REQUEST,open);
  },[]);
  if(!request)return null;
  return createPortal(<ArticleShareDialog key={request.sequence} item={request.item} onClose={()=>setRequest(null)}/>,document.body);
}
