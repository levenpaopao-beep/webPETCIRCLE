import React from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {App} from '../src/App';

export function renderPublicPage(route, initialData = {}) {
  return renderToStaticMarkup(
    <App
      initialPublicRoute={route}
      initialCategories={initialData.categories}
      initialProducts={initialData.products}
      initialProduct={initialData.product || null}
      initialRelatedProducts={initialData.relatedProducts || []}
    />,
  );
}
