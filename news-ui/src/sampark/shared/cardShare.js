import {validShareId} from './shareLinks.js';

export const CARD_SHARE_REQUEST = 'techaxis:card-share';
export function canShareArticle(item) {
  return Boolean(item && !item._published && !item._isInternalPublished && validShareId(item.share_id));
}

export function requestCardShare(item, returnFocus) {
  if (!canShareArticle(item)) return false;
  // Keep only the title and public lookup identifier, never personalized
  // recommendations or recipient details. The host lives outside card menus.
  window.dispatchEvent(new CustomEvent(CARD_SHARE_REQUEST,{
    detail:{item:{title:String(item.title||'Article'),share_id:item.share_id},returnFocus}
  }));
  return true;
}
