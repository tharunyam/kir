import React, { useEffect, useState, useMemo } from 'react';
import { AdminService } from '../services/adminService';
import '../../css/admin/BusinessDetails.css';
import { FaRupeeSign } from "react-icons/fa";
import { FaGift, FaCog, FaBuilding, FaTruck, FaStar, FaClipboardList, FaInbox, FaCheckCircle, FaCircle, FaUtensils, FaStore, FaShoppingCart, FaAppleAlt, FaChartBar, FaDollarSign, FaCreditCard, FaCogs, FaDownload } from 'react-icons/fa';

// Simple chart components
const MiniBarChart = ({ data = [], color = '#3b82f6' }) => {
  const max = Math.max(...data.map(d => d.value || 0));

};

const MiniLineChart = ({ data = [], color = '#3b82f6' }) => {
  const max = Math.max(...data);
  const min = Math.min(...data);
  const range = max - min || 1;
  const points = data.map((v, i) => {
    const x = (i / (data.length - 1)) * 100;
    const y = 100 - ((v - min) / range) * 100;
    return `${x},${y}`;
  }).join(' ');
  return (
    <svg className="mini-line-chart" viewBox="0 0 100 100" preserveAspectRatio="none">
      <polyline points={points} fill="none" stroke={color} strokeWidth="2" />
    </svg>
  );
};

const DonutChart = ({ data = [], size = 120 }) => {
  const total = data.reduce((sum, d) => sum + (d.value || 0), 0);

  let currentAngle = -90;
  const radius = 40;
  const centerX = 50;
  const centerY = 50;

  return (
    <svg className="donut-chart" width={size} height={size} viewBox="0 0 100 100">
      {data.map((d, i) => {
        const percentage = (d.value / total) * 100;
        const angle = (percentage / 100) * 360;
        const startAngle = currentAngle;
        const endAngle = currentAngle + angle;
        currentAngle = endAngle;

        const startRad = (startAngle * Math.PI) / 180;
        const endRad = (endAngle * Math.PI) / 180;

        const x1 = centerX + radius * Math.cos(startRad);
        const y1 = centerY + radius * Math.sin(startRad);
        const x2 = centerX + radius * Math.cos(endRad);
        const y2 = centerY + radius * Math.sin(endRad);

        const largeArc = angle > 180 ? 1 : 0;

        const pathData = [
          `M ${centerX} ${centerY}`,
          `L ${x1} ${y1}`,
          `A ${radius} ${radius} 0 ${largeArc} 1 ${x2} ${y2}`,
          'Z'
        ].join(' ');

        return <path key={i} d={pathData} fill={d.color || '#3b82f6'} />;
      })}
      <circle cx={centerX} cy={centerY} r={25} fill="white" />
    </svg>
  );
};

const toCurrency = (n) => (n == null ? '-' : `₹${Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`);
const toNumber = (n) => (n == null ? '-' : Number(n).toLocaleString('en-IN'));
const formatDate = (s) => { try { return s ? new Date(s).toLocaleString() : '-'; } catch (e) { return s || '-'; } };
const last4 = (v) => (v ? String(v).slice(-4) : '-');

// Excel download functions
const downloadMenuExcel = (menuData, businessType) => {
  const menuItems = menuData?.menu_items || [];
  const groceries = menuData?.grocery_products || [];

  // Combine menu items and grocery products
  const allItems = [
    ...menuItems.map(item => ({
      'Item Name': item.name || '-',
      'Type': 'Restaurant',
      'Category': item.category || '-',
      'Size': item.size_label || '-',
      'Price': item.price || 0,
      'Status': item.is_active ? 'Active' : 'Inactive',
      'Updated At': formatDate(item.updated_at),
      'Item ID': item.item_id || '-'
    })),
    ...groceries.map(product => ({
      'Item Name': product.name || '-',
      'Type': 'Grocery',
      'Category': product.category_id || '-',
      'Size': '-',
      'Price': product.price || 0,
      'Status': product.is_active !== false ? 'Active' : 'Inactive',
      'Updated At': formatDate(product.updated_at),
      'Item ID': product.product_id || '-'
    }))
  ];

  if (allItems.length === 0) {
    alert('No menu items to export');
    return;
  }

  // Convert to CSV
  const headers = Object.keys(allItems[0]);
  const csvContent = [
    headers.join(','),
    ...allItems.map(item =>
      headers.map(header => {
        const value = item[header];
        // Escape commas and quotes in CSV
        return typeof value === 'string' && (value.includes(',') || value.includes('"'))
          ? `"${value.replace(/"/g, '""')}"`
          : value;
      }).join(',')
    )
  ].join('\n');

  // Download file
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const link = document.createElement('a');
  const url = URL.createObjectURL(blob);
  link.setAttribute('href', url);
  link.setAttribute('download', `menu_items_${new Date().toISOString().split('T')[0]}.csv`);
  link.style.visibility = 'hidden';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
};

const downloadPaymentsExcel = (paymentsData, orderData) => {
  const payments = paymentsData?.recent_payments || [];
  const orders = orderData || [];

  if (payments.length === 0) {
    alert('No payment data to export');
    return;
  }

  // Combine payment and order data
  const paymentOrderData = payments.map(payment => {
    const relatedOrder = orders.find(order => order.order_id === payment.order_id);
    return {
      'Payment ID': payment.id || '-',
      'Order ID': payment.order_id || '-',
      'Payment Status': payment.status || '-',
      'Payment Method': payment.method || '-',
      'Payment Amount': payment.amount || 0,
      'Order Status': relatedOrder?.status || relatedOrder?.order_status || '-',
      'Order Amount': relatedOrder?.amount || 0,
      'User ID': payment.user_id || relatedOrder?.user_id || relatedOrder?.customer_id || '-',
      'Customer Email': relatedOrder?.email || relatedOrder?.customer_email || '-',
      'Customer Phone': relatedOrder?.phone || relatedOrder?.mobile || relatedOrder?.customer_phone || '-',
      'Transaction ID': payment.transaction_id || payment.txn_id || payment.razorpay_payment_id || payment.payment_id || '-',
      'Payment Created': formatDate(payment.created_at),
      'Order Created': formatDate(relatedOrder?.created_at)
    };
  });

  // Convert to CSV
  const headers = Object.keys(paymentOrderData[0]);
  const csvContent = [
    headers.join(','),
    ...paymentOrderData.map(item =>
      headers.map(header => {
        const value = item[header];
        // Escape commas and quotes in CSV
        return typeof value === 'string' && (value.includes(',') || value.includes('"'))
          ? `"${value.replace(/"/g, '""')}"`
          : value;
      }).join(',')
    )
  ].join('\n');

  // Download file
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const link = document.createElement('a');
  const url = URL.createObjectURL(blob);
  link.setAttribute('href', url);
  link.setAttribute('download', `payments_orders_${new Date().toISOString().split('T')[0]}.csv`);
  link.style.visibility = 'hidden';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
};

// Paginated Full Menu Section Component
function PaginatedFullMenuSection({ data }) {
  const [currentPage, setCurrentPage] = useState(1);
  const menuItems = data?.menu_items || [];
  const groceries = data?.grocery_products || [];

  // Combine menu items and grocery products
  const allItems = [
    ...menuItems.map(item => ({ ...item, type: 'Restaurant', item_key: `menu_${item.item_id}` })),
    ...groceries.map(product => ({
      ...product,
      type: 'Grocery',
      item_key: `grocery_${product.product_id}`,
      item_id: product.product_id,
      category: product.category_id,
      size_label: '-',
      price: product.price || 0,
      is_active: true
    }))
  ];

  const itemsPerPage = 10;
  const totalPages = Math.ceil(allItems.length / itemsPerPage);
  const startIndex = (currentPage - 1) * itemsPerPage;
  const endIndex = startIndex + itemsPerPage;
  const currentItems = allItems.slice(startIndex, endIndex);

  return (
    <div>
      <div className="kpi-row">
        <div className="kpi"><div className="kpi-value">{toNumber(menuItems.length)}</div><div className="kpi-label">Restaurant Items</div></div>
        <div className="kpi"><div className="kpi-value">{toNumber(groceries.length)}</div><div className="kpi-label">Grocery Products</div></div>
        <div className="kpi"><div className="kpi-value">{toNumber(allItems.length)}</div><div className="kpi-label">Total Items</div></div>
      </div>
      <div className="scroll-x" style={{ marginTop: 12 }}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Item</th>
              <th>Category</th>
              <th>Size</th>
              <th>Price</th>
              <th>Status</th>
              <th>Updated</th>
            </tr>
          </thead>
          <tbody>
            {currentItems.map(it => (
              <tr key={it.item_key}>
                <td>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    {it.image && <img className="thumb" src={it.image} alt={it.name} />}
                    {it.name}
                  </div>
                </td>
                <td>{it.category}</td>
                <td>{it.size_label || '-'}</td>
                <td>{toCurrency(it.price)}</td>
                <td><span className={`badge ${it.is_active ? 'success' : 'neutral'}`}>{it.is_active ? 'Active' : 'Inactive'}</span></td>
                <td>{formatDate(it.updated_at)}</td>
              </tr>
            ))}
            {!allItems.length && (
              <tr>
                <td colSpan="6" className="muted">No items</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {totalPages > 1 && (
        <div className="pagination">
          <button
            className="pagination-card"
            onClick={() => setCurrentPage(prev => Math.max(1, prev - 1))}
            disabled={currentPage === 1}
          >
            <span className="pagination-arrow">‹</span>
          </button>
          <div className="pagination-card page-info">
            <span className="current-page">{currentPage}</span> of <span className="total-pages">{totalPages}</span>
          </div>
          <button
            className="pagination-card"
            onClick={() => setCurrentPage(prev => Math.min(totalPages, prev + 1))}
            disabled={currentPage === totalPages}
          >
            <span className="pagination-arrow">›</span>
          </button>
        </div>
      )}
    </div>
  );
}

// Paginated All Orders Section Component
function PaginatedAllOrdersSection({ data }) {
  const [currentPage, setCurrentPage] = useState(1);
  const a = data?.consumer_report || {};
  const recent = data?.recent_orders || [];
  const itemsPerPage = 10;
  const totalPages = Math.ceil(recent.length / itemsPerPage);
  const startIndex = (currentPage - 1) * itemsPerPage;
  const endIndex = startIndex + itemsPerPage;
  const currentOrders = recent.slice(startIndex, endIndex);

  // Debug: Log first order to see available fields
  if (recent.length > 0 && currentPage === 1) {
    console.log('Sample Order Data:', recent[0]);
  }

  return (
    <div>
      <div className="kpi-row">
        <div className="kpi"><div className="kpi-value">{toNumber(a.total_orders)}</div><div className="kpi-label">Total Orders</div></div>
        <div className="kpi"><div className="kpi-value">{toCurrency(a.total_revenue)}</div><div className="kpi-label">Total Revenue</div></div>
        <div className="kpi"><div className="kpi-value">{a.period_days ? `${a.period_days}d` : '-'}</div><div className="kpi-label">Period</div></div>
      </div>
      <div style={{ marginTop: 12 }} className="scroll-x">
        <table className="data-table">
          <thead>
            <tr>
              <th>Order ID</th>
              <th>Order Status</th>
              <th>Amount</th>
              <th>Payment Status</th>
              <th>Payment Method</th>
              <th>User ID</th>
              <th>Created</th>
            </tr>
          </thead>
          <tbody>
            {currentOrders.map(r => {
              const orderStatus = r.order_status || r.status || 'N/A';
              const paymentStatus = r.payment_status || r.paymentStatus || 'N/A';
              const paymentMethod = r.payment_method || r.paymentMethod || r.method || 'razorpay';
              const userId = r.user_id || r.userId || r.customer_id || '-';

              return (
                <tr key={r.order_id}>
                  <td><span className="link-text">#{r.order_id}</span></td>
                  <td><span className={`badge ${orderStatus === 'success' || orderStatus === 'completed' ? 'success' : orderStatus === 'pending' || orderStatus === 'processing' ? 'warning' : orderStatus === 'N/A' ? 'neutral' : 'danger'}`}>{orderStatus}</span></td>
                  <td>{toCurrency(r.amount)}</td>
                  <td><span className={`badge ${paymentStatus === 'success' || paymentStatus === 'paid' ? 'success' : paymentStatus === 'pending' ? 'warning' : paymentStatus === 'N/A' ? 'neutral' : 'danger'}`}>{paymentStatus}</span></td>
                  <td>{paymentMethod}</td>
                  <td>{userId}</td>
                  <td>{formatDate(r.created_at)}</td>
                </tr>
              );
            })}
            {!recent.length && (
              <tr>
                <td colSpan="7" className="muted">No recent orders</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {totalPages > 1 && (
        <div className="pagination">
          <button
            className="pagination-card"
            onClick={() => setCurrentPage(prev => Math.max(1, prev - 1))}
            disabled={currentPage === 1}
          >
            <span className="pagination-arrow">‹</span> Previous
          </button>
          <div className="pagination-card page-info">
            <span className="current-page">{currentPage}</span> of <span className="total-pages">{totalPages}</span>
          </div>
          <button
            className="pagination-card"
            onClick={() => setCurrentPage(prev => Math.min(totalPages, prev + 1))}
            disabled={currentPage === totalPages}
          >
            Next <span className="pagination-arrow">›</span>
          </button>
        </div>
      )}
    </div>
  );
}

export default function BusinessDetails() {
  const businessId = useMemo(() => {
    const parts = window.location.pathname.split('/').filter(Boolean);
    return decodeURIComponent(parts[2] || '');
  }, []);

  const [details, setDetails] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [showFullOverview, setShowFullOverview] = useState(false);
  const [showPaymentDetails, setShowPaymentDetails] = useState(false);
  const [selectedPayment, setSelectedPayment] = useState(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        setLoading(true);
        setError(null);
        const res = await AdminService.getBusinessDetails(businessId);
        const d = res?.business_details || res?.data?.business_details || res;
        if (mounted) setDetails(d || null);
        try {
          const alertsRes = await AdminService.getBusinessAlerts(businessId);
          const alertList = alertsRes?.alerts || alertsRes?.data?.alerts || alertsRes || [];
          if (mounted) setAlerts(Array.isArray(alertList) ? alertList : []);
        } catch (ae) {
          console.warn('Alerts fetch failed', ae);
          if (mounted) setAlerts(d?.alerts || []);
        }
      } catch (e) {
        console.error('Failed to load business details', e);
        if (mounted) setError('Failed to load business details');
      } finally {
        if (mounted) setLoading(false);
      }
    })();
    return () => { mounted = false; };
  }, [businessId]);

  if (loading) return <div className="loading">Loading business details...</div>;
  if (error) return <div className="error">{error}</div>;
  if (!details) return <div className="error">No details found</div>;

  const b = details?.basic_info || {};
  const si = details?.status_info || {};
  const name = b.business_name || 'Business Details';
  const status = si.operational_status;
  const verified = !!b.is_verified;
  const payOk = !!b.payment_status;
  const id = b.business_id;
  const outlet = b.outlet_code;
  const scope = Array.isArray(details?.scope_business_ids) ? details.scope_business_ids.length : 1;
  const businessType = b.business_type || '';

  // Determine menu label based on business type
  const menuLabel = businessType === 'R01' ? 'Products' : 'Menu Items';

  // Extract real business data
  const orders = details?.consumer_report || {};
  const analytics = details?.analytics || {};
  const menuData = details?.menu_management || {};
  const fleetData = details?.delivery_fleet || {};
  const paymentsData = details?.payments_settlements || {};
  const inventoryData = details?.inventory || {};
  const recentOrders = details?.recent_orders || details?.orders || [];
  const menuItems = menuData?.menu_items || [];
  const branches = details?.branches || [];

  // Debug logging for all businesses when no orders found
  if (recentOrders.length === 0) {
    console.log(`${businessType} Business - No recent orders found`);
    console.log('Available data keys:', Object.keys(details));
    console.log('details.recent_orders:', details?.recent_orders);
    console.log('details.orders:', details?.orders);
    console.log('Consumer report:', orders);
    console.log('Full details object:', details);
  } else {
    console.log(`Found ${recentOrders.length} recent orders`);
  }

  // Calculate metrics from real data
  const totalOrders = orders.total_orders || 0;
  const totalRevenue = orders.total_revenue || 0;
  const avgOrderValue = totalOrders > 0 ? totalRevenue / totalOrders : 0;
  const completionRate = analytics.completion_rate || 0;
  const customerRating = analytics.customer_rating || 0;

  // Payment metrics - Calculate from actual payment records
  const recentPayments = paymentsData?.recent_payments || [];

  // Calculate payment amounts by status from actual records
  let successAmount = 0;
  let pendingAmount = 0;
  let failedAmount = 0;
  let cancelledAmount = 0;

  recentPayments.forEach(payment => {
    const amount = payment.amount || 0;
    const status = (payment.status || '').toLowerCase();

    if (status === 'success' || status === 'paid' || status === 'completed') {
      successAmount += amount;
    } else if (status === 'pending' || status === 'processing') {
      pendingAmount += amount;
    } else if (status === 'failed') {
      failedAmount += amount;
    } else if (status === 'cancelled' || status === 'canceled') {
      cancelledAmount += amount;
    }
  });

  const totalPayments = successAmount + pendingAmount + failedAmount + cancelledAmount;

  // Fleet metrics
  const totalPartners = fleetData?.total_partners || 0;
  const availablePartners = fleetData?.available || 0;
  const onDelivery = fleetData?.on_delivery || 0;

  // Menu metrics - Include both menu items and grocery products
  const groceryProducts = menuData?.grocery_products || [];
  const activeMenuItems = menuItems.filter(item => item.is_active).length;
  const activeGroceryProducts = groceryProducts.filter(product => product.is_active !== false).length; // Assume active if not specified
  const totalActiveItems = activeMenuItems + activeGroceryProducts;
  const totalItems = menuItems.length + groceryProducts.length;
  const inactiveMenuItems = totalItems - totalActiveItems;

  // Generate chart data from recent orders
  const orderChartData = recentOrders.slice(0, 30).map((order, i) => ({
    label: `Order ${i + 1}`,
    value: order.amount || 0
  }));

  // Payment status breakdown for donut chart
  const paymentBreakdown = [
    { value: successAmount, color: '#10b981', label: 'Success' },
    { value: pendingAmount, color: '#f59e0b', label: 'Pending' },
    { value: failedAmount, color: '#ef4444', label: 'Failed' },
    { value: cancelledAmount, color: '#9ca3af', label: 'Cancelled' }
  ].filter(item => item.value > 0);

  // Menu category breakdown
  const menuCategories = {};
  menuItems.forEach(item => {
    const cat = item.category || 'Other';
    menuCategories[cat] = (menuCategories[cat] || 0) + 1;
  });
  const menuCategoryData = Object.entries(menuCategories).map(([label, value], i) => ({
    value,
    label,
    color: ['#3b82f6', '#f59e0b', '#10b981', '#8b5cf6', '#06b6d4'][i % 5]
  }));

  // Order status breakdown
  const orderStatusBreakdown = {};
  recentOrders.forEach(order => {
    const status = order.status || 'unknown';
    orderStatusBreakdown[status] = (orderStatusBreakdown[status] || 0) + 1;
  });
  const orderStatusData = Object.entries(orderStatusBreakdown).map(([label, value]) => {
    let color = '#9ca3af';
    if (label === 'success' || label === 'completed') color = '#10b981';
    else if (label === 'pending' || label === 'processing') color = '#f59e0b';
    else if (label === 'failed' || label === 'cancelled') color = '#ef4444';
    return { value, label, color };
  });

  return (
    <div className="biz-details">
      <header className="biz-header">
        <div className="title-row">
          <div className="breadcrumb">
            <span className="muted">DASHBOARD / BUSINESS ANALYTICS</span>
            <h2>{name}</h2>
          </div>
          <div className="header-actions">
            <button className="btn-secondary">SAVE</button>
            <button className="btn-secondary">EXPORT</button>
            <button className="btn-secondary">SHARE</button>
            <button className="btn-primary">SETTINGS</button>
          </div>
        </div>
        <div className="header-meta">
          <div className="badge-row">
            <span className={`badge ${status === 'active' ? 'success' : 'warning'}`}>{status || '-'}</span>
            <span className={`badge ${verified ? 'success' : 'neutral'}`}>{verified ? 'Verified' : 'Unverified'}</span>
            <span className={`badge ${payOk ? 'success' : 'danger'}`}>{payOk ? 'Payments OK' : 'Payments Off'}</span>
          </div>
          <span className="muted">Business ID: {id}</span>
        </div>
      </header>

      {/* Key Metrics Dashboard - Real Data */}
      <div className="metrics-hero">
        <div className="metric-card primary">
          <div className="metric-header">
            <span className="metric-label">TOTAL ORDERS</span>
            <span className="metric-change positive">{orders.period_days || 30}d period</span>
          </div>
          <div className="metric-value">{toNumber(totalOrders)}</div>
          <div className="metric-target">Revenue: {toCurrency(totalRevenue)}</div>
          <MiniLineChart data={orderChartData.map(d => d.value)} color="rgba(255,255,255,0.8)" />
        </div>

        <div className="metric-card">
          <div className="metric-header">
            <span className="metric-label">AVG ORDER VALUE</span>
            <span className="metric-change positive">Per order</span>
          </div>
          <div className="metric-value">{toCurrency(avgOrderValue)}</div>
          <div className="metric-target">Total: {toCurrency(totalRevenue)}</div>
          <MiniLineChart data={orderChartData.map(d => d.value)} color="#06b6d4" />
        </div>

        <div className="metric-card">
          <div className="metric-header">
            <span className="metric-label">COMPLETION RATE</span>
            <span className={`metric-change ${completionRate > 0.8 ? 'positive' : 'negative'}`}>
              {completionRate > 0.8 ? 'Good' : 'Needs improvement'}
            </span>
          </div>
          <div className="metric-value">{(completionRate * 100).toFixed(1)}%</div>
          <div className="metric-target">Rating: {customerRating.toFixed(1)} ⭐</div>
          <MiniLineChart data={Array.from({ length: 30 }, () => Math.random() * 20 + 80)} color="#06b6d4" />
        </div>

        <div className="metric-card">
          <div className="metric-header">
            <span className="metric-label">ACTIVE {businessType === 'R01' ? 'PRODUCTS' : 'MENU ITEMS'}</span>
            <span className="metric-change neutral">{totalItems} total</span>
          </div>
          <div className="metric-value">{toNumber(totalActiveItems)}</div>
          <MiniLineChart data={Array.from({ length: 30 }, () => totalActiveItems + Math.random() * 10)} color="#06b6d4" />
        </div>
      </div>

      {/* Analytics Grid - Real Business Data */}
      <div className="analytics-grid">
        {/* Order Revenue Chart */}
        <div className="chart-section large">
          <div className="section-header">
            <div>
              <h3>Recent Orders Revenue</h3>
              <p className="muted">Last {recentOrders.length} orders showing revenue distribution</p>
            </div>
            <div className="time-filter">
              <button className="filter-btn">DAY</button>
              <button className="filter-btn active">WEEK</button>
              <button className="filter-btn">MONTH</button>
            </div>
          </div>
          <div className="chart-container">
            <MiniBarChart data={orderChartData} color="#06b6d4" />
          </div>
        </div>

        {/* Payment Status Breakdown */}
        <div className="chart-section">
          <div className="section-header">
            <h3>Payment Status Breakdown</h3>
          </div>
          <div className="donut-container">
            <DonutChart data={paymentBreakdown} size={180} />
          </div>
          <div className="legend-grid">
            <div className="legend-item">
              <span className="legend-dot" style={{ background: '#10b981' }}></span>
              <span className="legend-label">SUCCESS</span>
              <span className="legend-value">{toCurrency(successAmount)}</span>
              <span className="legend-percent">{totalPayments > 0 ? ((successAmount / totalPayments) * 100).toFixed(0) : 0}%</span>
            </div>
            <div className="legend-item">
              <span className="legend-dot" style={{ background: '#f59e0b' }}></span>
              <span className="legend-label">PENDING</span>
              <span className="legend-value">{toCurrency(pendingAmount)}</span>
              <span className="legend-percent">{totalPayments > 0 ? ((pendingAmount / totalPayments) * 100).toFixed(0) : 0}%</span>
            </div>
            <div className="legend-item">
              <span className="legend-dot" style={{ background: '#ef4444' }}></span>
              <span className="legend-label">FAILED</span>
              <span className="legend-value">{toCurrency(failedAmount)}</span>
              <span className="legend-percent">{totalPayments > 0 ? ((failedAmount / totalPayments) * 100).toFixed(0) : 0}%</span>
            </div>
            <div className="legend-item">
              <span className="legend-dot" style={{ background: '#9ca3af' }}></span>
              <span className="legend-label">CANCELLED</span>
              <span className="legend-value">{toCurrency(cancelledAmount)}</span>
              <span className="legend-percent">{totalPayments > 0 ? ((cancelledAmount / totalPayments) * 100).toFixed(0) : 0}%</span>
            </div>
          </div>
        </div>

        {/* Business Performance */}
        <div className="chart-section">
          <div className="section-header">
            <h3>Business Performance</h3>
          </div>
          <div className="traffic-source">
            <div className="traffic-value">{customerRating.toFixed(1)} ⭐</div>
            <div className="traffic-label">CUSTOMER RATING</div>
            <p className="muted">Based on customer feedback and order completion rate of {(completionRate * 100).toFixed(1)}%</p>
          </div>
        </div>

        {/* Order Status Breakdown */}
        <div className="chart-section">
          <div className="section-header">
            <h3>Order Status Breakdown</h3>
            <p className="muted">Distribution of orders by status</p>
          </div>
          <div className="donut-container">
            <DonutChart data={orderStatusData} size={180} />
          </div>
          <div className="legend-grid">
            {orderStatusData.map((status, i) => (
              <div key={i} className="legend-item">
                <span className="legend-dot" style={{ background: status.color }}></span>
                <span className="legend-label">{status.label.toUpperCase()}</span>
                <span className="legend-value">{status.value}</span>
                <span className="legend-percent">{totalOrders > 0 ? ((status.value / totalOrders) * 100).toFixed(0) : 0}%</span>
              </div>
            ))}
          </div>
        </div>

        {/* Menu Categories */}
        <div className="chart-section">
          <div className="section-header">
            <h3>Menu Categories Breakdown</h3>
          </div>
          <div className="donut-container">
            <DonutChart data={menuCategoryData} size={140} />
          </div>
          <div className="legend-grid">
            {menuCategoryData.slice(0, 4).map((cat, i) => (
              <div key={i} className="legend-item">
                <span className="legend-dot" style={{ background: cat.color }}></span>
                <span className="legend-label">{cat.label.toUpperCase()}</span>
                <span className="legend-value">{cat.value}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Quick Stats */}
        <div className="quick-stats-row">
          <div className="stat-card">
            <div className="stat-value">{toNumber(totalOrders)}</div>
            <div className="stat-label">TOTAL ORDERS</div>
            <p className="muted">Orders received in the last {orders.period_days || 30} days period</p>
            <MiniBarChart data={orderChartData.slice(0, 15)} color="#3b82f6" />
          </div>
          <div className="stat-card">
            <div className="stat-value">{toNumber(menuItems.length)}</div>
            <div className="stat-label">MENU ITEMS</div>
            <p className="muted">{activeMenuItems} active items across {Object.keys(menuCategories).length} categories</p>
            <MiniBarChart data={menuCategoryData.map(c => ({ value: c.value }))} color="#06b6d4" />
          </div>
          <div className="stat-card">
            <div className="stat-value">{toNumber(totalPartners)}</div>
            <div className="stat-label">DELIVERY PARTNERS</div>
            <p className="muted">{availablePartners} available, {onDelivery} on delivery</p>
            <MiniBarChart data={Array.from({ length: 15 }, (_, i) => ({ value: Math.random() * totalPartners }))} color="#0ea5e9" />
          </div>
          <div className="stat-card">
            <div className="stat-value">{toNumber(availablePartners)}</div>
            <div className="stat-label">AVAILABLE PARTNERS</div>
            <p className="muted">Ready for delivery assignments</p>
            <MiniBarChart data={Array.from({ length: 15 }, (_, i) => ({ value: Math.random() * availablePartners }))} color="#10b981" />
          </div>
          <div className="stat-card">
            <div className="stat-value">{toNumber(branches.length || 1)}</div>
            <div className="stat-label">BRANCHES</div>
            <p className="muted">Business outlets and locations</p>
            <MiniBarChart data={Array.from({ length: 15 }, () => ({ value: Math.random() * (branches.length || 1) }))} color="#84cc16" />
          </div>
        </div>
      </div>

      {/* Data Tables Section - Real Business Data */}
      <div className="tables-section">
        {/* Recent Orders Table */}
        <div className="table-card">
          <div className="section-header">
            <h3>Recent Orders</h3>
            <span className="muted">Last {recentOrders.length} orders</span>
          </div>
          <div className="scroll-x">
            <table className="data-table">
              <thead>
                <tr>
                  <th>ORDER ID</th>
                  <th>STATUS</th>
                  <th>AMOUNT</th>
                  <th>DATE</th>
                </tr>
              </thead>
              <tbody>
                {recentOrders.slice(0, 5).map(order => {
                  const amount = order.amount || 0;
                  const maxAmount = Math.max(...recentOrders.map(o => o.amount || 0));
                  const percentage = maxAmount > 0 ? (amount / maxAmount) * 100 : 0;
                  return (
                    <tr key={order.order_id}>
                      <td><span className="link-text">#{order.order_id}</span></td>
                      <td>
                        <span className={`badge ${order.status === 'success' ? 'success' : order.status === 'pending' ? 'warning' : 'danger'}`}>
                          {order.status}
                        </span>
                      </td>
                      <td>
                        <div>{toCurrency(amount)}</div>
                        <div className="progress-bar" style={{ marginTop: 4 }}>
                          <div className="progress-fill" style={{ width: `${percentage}%`, background: '#06b6d4' }}></div>
                        </div>
                      </td>
                      <td>{formatDate(order.created_at)}</td>
                    </tr>
                  );
                })}
                {!recentOrders.length && (
                  <tr>
                    <td colSpan="4" className="muted">No recent orders</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Top Selling Items */}
        <div className="table-card">
          <div className="section-header">
            <h3>Top Selling Items</h3>
            <span className="muted">Restaurant & Grocery items</span>
          </div>
          <div className="scroll-x">
            <table className="data-table">
              <thead>
                <tr>
                  <th>ITEM</th>
                  <th>TYPE</th>
                  <th>CATEGORY</th>
                  <th>PRICE</th>
                  <th>STATUS</th>
                </tr>
              </thead>
              <tbody>
                {[
                  ...menuItems.slice(0, 5).map(item => ({ ...item, type: 'Restaurant', key: `menu_${item.item_id}` })),
                  ...(menuData?.grocery_products || []).slice(0, 5).map(product => ({
                    ...product,
                    type: 'Grocery',
                    key: `grocery_${product.product_id}`,
                    item_id: product.product_id,
                    category: product.category_id,
                    price: product.price || 0,
                    is_active: true
                  }))
                ].slice(0, 10).map(item => (
                  <tr key={item.key}>
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        {item.image && <img className="thumb" src={item.image} alt={item.name} />}
                        <span className="link-text">{item.name}</span>
                      </div>
                    </td>
                    <td><span className={`badge ${item.type === 'Restaurant' ? 'success' : 'neutral'}`}>{item.type}</span></td>
                    <td>{item.category || '-'}</td>
                    <td>{toCurrency(item.price)}</td>
                    <td>
                      <span className={`badge ${item.is_active ? 'success' : 'neutral'}`}>
                        {item.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                  </tr>
                ))}
                {!menuItems.length && !(menuData?.grocery_products || []).length && (
                  <tr>
                    <td colSpan="5" className="muted">No items available</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Detailed Business Information Sections - Inline Display */}
      <div className="detailed-sections">
        {/* Business Overview Section */}
        <div className="detail-section variant-overview">
          <div className="section-header-inline">
            <div className="section-icon"><FaChartBar /></div>
            <h3>Business Overview</h3>
            <button className="btn-view-more-header" onClick={() => setShowFullOverview(true)}>
              View Full Details
            </button>
          </div>
          <OverviewSection data={details} isLimited={true} onViewMore={null} />
        </div>

        {/* Financial Details Section */}
        <div className="detail-section variant-financials">
          <div className="section-header-inline">
            <div className="section-icon"><FaRupeeSign /></div>
            <h3>Financial Details</h3>
          </div>
          <FinancialsSection data={details?.financials || {}} />
        </div>

        {/* Offers & Promotions Section */}
        <div className="detail-section variant-offers">
          <div className="section-header-inline">
            <div className="section-icon"><FaGift /></div>
            <h3>Offers & Promotions</h3>
          </div>
          <OffersSection data={details?.offers || {}} />
        </div>

        {/* Business Settings Section */}
        <div className="detail-section variant-ops">
          <div className="section-header-inline">
            <div className="section-icon"><FaCogs /></div>
            <h3>Business Settings</h3>
          </div>
          <OpsSettingsSection data={details?.business_settings || {}} />
        </div>

        {/* Branches Section */}
        <div className="detail-section variant-branches">
          <div className="section-header-inline">
            <div className="section-icon"><FaStore /></div>
            <h3>Branches</h3>
          </div>
          <BranchesSection data={branches} businessType={businessType} />
        </div>

        {/* System Alerts Section */}
        {alerts.length > 0 && (
          <div className="detail-section variant-flags">
            <div className="section-header-inline">
              <div className="section-icon"><FaInbox /></div>
              <h3>System Alerts ({alerts.length})</h3>
            </div>
            <AlertsSection businessId={businessId} alerts={alerts} />
          </div>
        )}

        {/* Payment Details Section */}
        <div className="detail-section variant-payments">
          <div className="section-header-inline">
            <div className="section-icon"><FaCreditCard /></div>
            <h3>Payment and order Details</h3>
            <button className="btn-download-excel" onClick={() => downloadPaymentsExcel(paymentsData, recentOrders)}>
              <FaDownload /> Download
            </button>
          </div>
          <PaymentsSection data={paymentsData} onViewDetails={(payment) => {
            setSelectedPayment(payment);
            setShowPaymentDetails(true);
          }} />
        </div>

        {/* Full Menu Section - Beside Payment Details */}
        <div className="detail-section variant-menu">
          <div className="section-header-inline">
            <div className="section-icon">{businessType === 'G01' ? <FaShoppingCart /> : <FaUtensils />}</div>
            <h3>{menuLabel}</h3>
            <button className="btn-download-excel" onClick={() => downloadMenuExcel(menuData, businessType)}>
              <FaDownload /> Download
            </button>
          </div>
          <PaginatedFullMenuSection data={menuData} />
        </div>

      </div>

      {/* Full Overview Modal */}
      {showFullOverview && (
        <div className="modal-backdrop" onClick={() => setShowFullOverview(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3><FaChartBar /> Complete Business Overview</h3>
              <button onClick={() => setShowFullOverview(false)}>×</button>
            </div>
            <div className="modal-body">
              <OverviewSection data={details} isLimited={false} />
            </div>
          </div>
        </div>
      )}

      {/* Payment Details Modal */}
      {showPaymentDetails && (
        <div className="modal-backdrop" onClick={() => setShowPaymentDetails(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3><FaCreditCard /> Complete Payment & Order Details</h3>
              <button onClick={() => setShowPaymentDetails(false)}>×</button>
            </div>
            <div className="modal-body">
              <PaymentDetailsModal payment={selectedPayment} orderData={recentOrders} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// Modal Section Components
function OverviewSection({ data, isLimited = false, onViewMore }) {
  const b = data?.basic_info || {};
  const s = data?.status_info || {};
  const o = data?.owner_details || {};

  if (isLimited) {
    // Show limited data inline
    return (
      <div className="two-col">
        <div>
          <h4>Basic Info</h4>
          <div className="info-grid">
            <div className="info"><span className="label">Name</span><span className="value">{b.business_name}</span></div>
            <div className="info"><span className="label">Outlet</span><span className="value">{b.outlet_name} ({b.outlet_code})</span></div>
            <div className="info"><span className="label">Category</span><span className="value">{b.business_category_detailed || b.business_category}</span></div>
            <div className="info"><span className="label">Contact</span><span className="value">{b.phone}</span></div>
          </div>
        </div>
        <div>
          <h4>Status</h4>
          <div className="badge-row">
            <span className={`badge ${s.operational_status === 'active' ? 'success' : 'warning'}`}>{s.operational_status || '-'}</span>
            <span className={`badge ${b.is_verified ? 'success' : 'neutral'}`}>{b.is_verified ? 'Verified' : 'Unverified'}</span>
          </div>
          <div className="info-grid" style={{ marginTop: 8 }}>
            <div className="info"><span className="label">Hygiene</span><span className="value">{s.hygiene_rating ?? '-'}</span></div>
            <div className="info"><span className="label">Reliability</span><span className="value">{s.reliability_score ?? '-'}</span></div>
          </div>
          <div style={{ marginTop: 8 }}>
            <h4 style={{ margin: 0 }}>Owner</h4>
            <div className="info-grid three-col">
              <div className="info"><span className="label">Name</span><span className="value">{o.owner_name || '-'}</span></div>
              <div className="info"><span className="label">KYC</span><span className="value">{o.kyc_status || '-'}</span></div>
              <div className="info"><span className="label">Bank</span><span className="value">{o.bank_status || '-'}</span></div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Show full data in modal - single column layout
  return (
    <div className="modal-overview-content">
      <div className="modal-section">
        <h4>BASIC INFO</h4>
        <div className="modal-info-grid">
          <div className="modal-info-row">
            <span className="modal-label">Name</span>
            <span className="modal-value">{b.business_name}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Outlet</span>
            <span className="modal-value">{b.outlet_name} ({b.outlet_code})</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Category</span>
            <span className="modal-value">{b.business_category_detailed || b.business_category}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Type</span>
            <span className="modal-value">{b.business_type_detailed || b.business_type}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Contact</span>
            <span className="modal-value">{b.phone} / {b.email}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Address</span>
            <span className="modal-value">{b.address}, {b.city}, {b.state} - {b.pincode}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Geo</span>
            <span className="modal-value">{b.latitude}, {b.longitude}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Created</span>
            <span className="modal-value">{formatDate(b.created_at)}</span>
          </div>
        </div>
      </div>
    </div>
  );
}

function FinancialsSection({ data }) {
  return (
    <div className="two-col">
      <div>
        <h4>Tax & Identity</h4>
        <div className="info-grid">
          <div className="info"><span className="label">PAN</span><span className="value">{data.owner_pan || '-'}</span></div>
          <div className="info"><span className="label">GSTIN</span><span className="value">{data.gstin || '-'}</span></div>
          <div className="info"><span className="label">FSSAI</span><span className="value">{data.fssai_certification_number || '-'}</span></div>
          <div className="info"><span className="label">Updated</span><span className="value">{formatDate(data.updated_at)}</span></div>
        </div>
      </div>
      <div>
        <h4>Banking & Razorpay</h4>
        <div className="info-grid">
          <div className="info"><span className="label">IFSC</span><span className="value">{data.ifsc_code || '-'}</span></div>
          <div className="info"><span className="label">Account#</span><span className="value">****{last4(data.account_number)}</span></div>
          <div className="info"><span className="label">Razorpay Key</span><span className="value">{data.razor_pay_key_id || '-'}</span></div>
          <div className="info"><span className="label">Webhook</span><span className="value">{data.razor_webhook_secret || '-'}</span></div>
        </div>
      </div>
    </div>
  );
}

function OrdersAnalyticsSection({ data }) {
  const a = data?.consumer_report || {};
  const recent = data?.recent_orders || [];
  return (
    <div>
      <div className="kpi-row">
        <div className="kpi"><div className="kpi-value">{toNumber(a.total_orders)}</div><div className="kpi-label">Total Orders</div></div>
        <div className="kpi"><div className="kpi-value">{toCurrency(a.total_revenue)}</div><div className="kpi-label">Total Revenue</div></div>
        <div className="kpi"><div className="kpi-value">{a.period_days ? `${a.period_days}d` : '-'}</div><div className="kpi-label">Period</div></div>
      </div>
      <div style={{ marginTop: 12 }} className="scroll-x">
        <table className="data-table">
          <thead>
            <tr>
              <th>Order</th>
              <th>Status</th>
              <th>Amount</th>
              <th>Created</th>
              <th>User</th>
            </tr>
          </thead>
          <tbody>
            {recent.map(r => (
              <tr key={r.order_id}>
                <td>#{r.order_id}</td>
                <td><span className={`badge ${r.status === 'success' ? 'success' : r.status === 'pending' ? 'warning' : 'danger'}`}>{r.status}</span></td>
                <td>{toCurrency(r.amount)}</td>
                <td>{formatDate(r.created_at)}</td>
                <td>{r.user_id}</td>
              </tr>
            ))}
            {!recent.length && (
              <tr>
                <td colSpan="5" className="muted">No recent orders</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function RatingsSection({ data }) {
  const ar = data?.analytics || {};
  return (
    <div>
      <h4>Performance & Ratings</h4>
      <div className="kpi-row">
        <div className="kpi"><div className="kpi-value">{ar.customer_rating ?? '-'}</div><div className="kpi-label">Customer Rating</div></div>
        <div className="kpi"><div className="kpi-value">{ar.completion_rate != null ? `${Math.round(ar.completion_rate * 100)}%` : '-'}</div><div className="kpi-label">Completion</div></div>
        <div className="kpi"><div className="kpi-value">{ar.average_order_value != null ? toCurrency(ar.average_order_value) : '-'}</div><div className="kpi-label">Avg Order Value</div></div>
      </div>
    </div>
  );
}

function AlertsSection({ businessId, alerts }) {
  return (
    <div>
      <h4>Active Alerts</h4>
      {alerts?.length ? alerts.map(a => (
        <div key={a.id || a.alert_id} className={`alert-row ${a.severity || ''}`}>
          <strong>{a.alert_type}</strong> - {a.title || a.name}
          <div className="muted">{a.message || a.description}</div>
        </div>
      )) : <div>No active alerts</div>}
    </div>
  );
}

function MenuSection({ data }) {
  const menuItems = data?.menu_items || [];
  const groceries = data?.grocery_products || [];
  return (
    <div>
      <h4>Menu Management</h4>
      <div className="kpi-row">
        <div className="kpi"><div className="kpi-value">{toNumber(menuItems.length)}</div><div className="kpi-label">Restaurant Items</div></div>
        <div className="kpi"><div className="kpi-value">{toNumber(groceries.length)}</div><div className="kpi-label">Grocery Products</div></div>
      </div>
      <div className="scroll-x" style={{ marginTop: 12 }}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Item</th>
              <th>Category</th>
              <th>Size</th>
              <th>Price</th>
              <th>Status</th>
              <th>Updated</th>
            </tr>
          </thead>
          <tbody>
            {menuItems.map(it => (
              <tr key={it.item_id}>
                <td>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    {it.image && <img className="thumb" src={it.image} alt={it.name} />}
                    {it.name}
                  </div>
                </td>
                <td>{it.category}</td>
                <td>{it.size_label}</td>
                <td>{toCurrency(it.price)}</td>
                <td><span className={`badge ${it.is_active ? 'success' : 'neutral'}`}>{it.is_active ? 'Active' : 'Inactive'}</span></td>
                <td>{formatDate(it.updated_at)}</td>
              </tr>
            ))}
            {!menuItems.length && (
              <tr>
                <td colSpan="6" className="muted">No items</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function FleetSection({ data }) {
  const partners = data?.partners || [];
  return (
    <div>
      <h4>Delivery Fleet</h4>
      <div className="kpi-row">
        <div className="kpi"><div className="kpi-value">{toNumber(data?.total_partners)}</div><div className="kpi-label">Total</div></div>
        <div className="kpi"><div className="kpi-value">{toNumber(data?.available)}</div><div className="kpi-label">Available</div></div>
        <div className="kpi"><div className="kpi-value">{toNumber(data?.on_delivery)}</div><div className="kpi-label">On Delivery</div></div>
      </div>
      <div className="scroll-x" style={{ marginTop: 12 }}>
        <table className="data-table">
          <thead>
            <tr>
              <th>User</th>
              <th>Vehicle</th>
              <th>Number</th>
              <th>Phone</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {partners.map(p => (
              <tr key={p.user_id}>
                <td>{p.user_id}</td>
                <td>{p.vehicle_type}</td>
                <td>{p.vehicle_number}</td>
                <td>{p.phone_number}</td>
                <td><span className={`badge ${p.status === '1' ? 'success' : 'neutral'}`}>{p.status === '1' ? 'Online' : 'Offline'}</span></td>
              </tr>
            ))}
            {!partners.length && (
              <tr>
                <td colSpan="5" className="muted">No partners</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function InventorySection({ data }) {
  return (
    <div>
      <h4>Inventory</h4>
      <div className="kpi-row">
        <div className="kpi"><div className="kpi-value">{toNumber(data?.low_stock_variants?.length || 0)}</div><div className="kpi-label">Low Stock</div></div>
        <div className="kpi"><div className="kpi-value">{toNumber(data?.bom_items?.length || 0)}</div><div className="kpi-label">BOM Items</div></div>
      </div>
    </div>
  );
}

function OffersSection({ data }) {
  const count = Array.isArray(data) ? data.length : (data?.offers?.length || data?.active_offers || 0);
  return (
    <div className="enhanced-section-content">
      <div className="stat-highlight">
        <div className="stat-highlight-content">
          <div className="stat-highlight-value">{count}</div>
          <div className="stat-highlight-label">Active Offers</div>
        </div>
      </div>
      {count === 0 && (
        <div className="empty-state">
          <div className="empty-state-icon">
            <FaInbox />
          </div>
          <div className="empty-state-text">No active offers or promotions at the moment</div>
        </div>
      )}
    </div>
  );
}

function PaymentsSection({ data, onViewDetails }) {
  const [currentPage, setCurrentPage] = useState(1);
  const [selectedFilter, setSelectedFilter] = useState('Monthly');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const totals = data?.totals || {};
  const recent = data?.recent_payments || [];

  const dateFilters = ['Today', 'Weekly', 'Monthly', 'Quarterly', 'Half Yearly', 'Yearly', 'Custom'];

  // Date filtering function
  const getFilteredPayments = () => {
    if (!recent || recent.length === 0) return [];

    const now = new Date();
    let filteredPayments = [...recent];

    switch (selectedFilter) {
      case 'Today':
        filteredPayments = recent.filter(payment => {
          if (!payment.created_at) return false;
          const paymentDate = new Date(payment.created_at);
          return paymentDate.toDateString() === now.toDateString();
        });
        break;

      case 'Weekly':
        const weekAgo = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
        filteredPayments = recent.filter(payment => {
          if (!payment.created_at) return false;
          const paymentDate = new Date(payment.created_at);
          return paymentDate >= weekAgo && paymentDate <= now;
        });
        break;

      case 'Monthly':
        const monthAgo = new Date(now.getFullYear(), now.getMonth() - 1, now.getDate());
        filteredPayments = recent.filter(payment => {
          if (!payment.created_at) return false;
          const paymentDate = new Date(payment.created_at);
          return paymentDate >= monthAgo && paymentDate <= now;
        });
        break;

      case 'Quarterly':
        const quarterAgo = new Date(now.getFullYear(), now.getMonth() - 3, now.getDate());
        filteredPayments = recent.filter(payment => {
          if (!payment.created_at) return false;
          const paymentDate = new Date(payment.created_at);
          return paymentDate >= quarterAgo && paymentDate <= now;
        });
        break;

      case 'Half Yearly':
        const halfYearAgo = new Date(now.getFullYear(), now.getMonth() - 6, now.getDate());
        filteredPayments = recent.filter(payment => {
          if (!payment.created_at) return false;
          const paymentDate = new Date(payment.created_at);
          return paymentDate >= halfYearAgo && paymentDate <= now;
        });
        break;

      case 'Yearly':
        const yearAgo = new Date(now.getFullYear() - 1, now.getMonth(), now.getDate());
        filteredPayments = recent.filter(payment => {
          if (!payment.created_at) return false;
          const paymentDate = new Date(payment.created_at);
          return paymentDate >= yearAgo && paymentDate <= now;
        });
        break;

      case 'Custom':
        if (startDate && endDate) {
          const start = new Date(startDate);
          const end = new Date(endDate);
          end.setHours(23, 59, 59, 999); // Include the entire end date
          
          filteredPayments = recent.filter(payment => {
            if (!payment.created_at) return false;
            const paymentDate = new Date(payment.created_at);
            return paymentDate >= start && paymentDate <= end;
          });
        }
        break;

      default:
        filteredPayments = recent;
    }

    return filteredPayments;
  };

  const filteredPayments = getFilteredPayments();
  const itemsPerPage = 12;
  const totalPages = Math.ceil(filteredPayments.length / itemsPerPage);
  const startIndex = (currentPage - 1) * itemsPerPage;
  const endIndex = startIndex + itemsPerPage;
  const currentPayments = filteredPayments.slice(startIndex, endIndex);

  // Reset to first page when filter changes
  const handleFilterChange = (filter) => {
    setSelectedFilter(filter);
    setCurrentPage(1);
  };

  // Handle custom date range application
  const handleApplyDateRange = () => {
    if (startDate && endDate) {
      setCurrentPage(1);
      console.log('Applying date range:', startDate, 'to', endDate);
      // The filtering will happen automatically through getFilteredPayments
    }
  };

  return (
    <div>
      {/* Date Filter Buttons */}
      <div className="date-filter-row">
        {dateFilters.map(filter => (
          <button
            key={filter}
            className={`date-filter-btn ${selectedFilter === filter ? 'active' : ''}`}
            onClick={() => handleFilterChange(filter)}
          >
            {filter}
          </button>
        ))}
      </div>

      {/* Custom Date Range Fields - Second Row */}
      {selectedFilter === 'Custom' && (
        <div className="custom-date-range">
          <div className="date-input-group">
            <label htmlFor="start-date">From Date</label>
            <input
              id="start-date"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="date-input"
              placeholder="dd-mm-yyyy"
            />
          </div>
          <div className="date-input-group">
            <label htmlFor="end-date">To Date</label>
            <input
              id="end-date"
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="date-input"
              placeholder="dd-mm-yyyy"
              min={startDate}
            />
          </div>
          <button
            className="apply-date-btn"
            onClick={handleApplyDateRange}
            disabled={!startDate || !endDate}
          >
            Apply
          </button>
        </div>
      )}

      <div className="kpi-row">
        <div className="kpi"><div className="kpi-value">{toNumber(filteredPayments.length)}</div><div className="kpi-label">Filtered Results</div></div>
        <div className="kpi"><div className="kpi-value">{toCurrency(totals.success_amount)}</div><div className="kpi-label">Success</div></div>
        <div className="kpi"><div className="kpi-value">{toCurrency(totals.pending_amount)}</div><div className="kpi-label">Pending</div></div>
        <div className="kpi"><div className="kpi-value">{toCurrency(totals.failed_amount)}</div><div className="kpi-label">Failed</div></div>
      </div>
      <div className="scroll-x" style={{ marginTop: 12 }}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Order ID</th>
              <th>Status</th>
              <th>Method</th>
              <th>Amount</th>
              <th>Created</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {currentPayments.map(r => (
              <tr key={r.id}>
                <td><span className="link-text">#{r.order_id}</span></td>
                <td><span className={`badge ${r.status === 'success' ? 'success' : r.status === 'pending' ? 'warning' : 'danger'}`}>{r.status}</span></td>
                <td>{r.method}</td>
                <td>{toCurrency(r.amount)}</td>
                <td>{formatDate(r.created_at)}</td>
                <td>
                  <button
                    className="btn-view-details-row"
                    onClick={() => onViewDetails(r)}
                    title="View payment details"
                  >
                    View
                  </button>
                </td>
              </tr>
            ))}
            {!recent.length && (
              <tr>
                <td colSpan="6" className="muted">No payments</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {totalPages > 1 && (
        <div className="pagination">
          <button
            className="pagination-card"
            onClick={() => setCurrentPage(prev => Math.max(1, prev - 1))}
            disabled={currentPage === 1}
          >
            <span className="pagination-arrow">‹</span>
          </button>
          <div className="pagination-card page-info">
            <span className="current-page">{currentPage}</span> of <span className="total-pages">{totalPages}</span>
          </div>
          <button
            className="pagination-card"
            onClick={() => setCurrentPage(prev => Math.min(totalPages, prev + 1))}
            disabled={currentPage === totalPages}
          >
            <span className="pagination-arrow">›</span>
          </button>
        </div>
      )}
    </div>
  );
}

function OpsSettingsSection({ data }) {
  const settings = [
    {
      label: 'Delivery Charges',
      value: data?.delivery_charges ? 'Configured' : 'Not Set',
      status: data?.delivery_charges ? 'success' : 'neutral',
      icon: <FaTruck />
    },
    {
      label: 'Points Configuration',
      value: data?.points_configuration ? 'Configured' : 'Not Set',
      status: data?.points_configuration ? 'success' : 'neutral',
      icon: <FaStar />
    },
    {
      label: 'Order Types',
      value: Array.isArray(data?.order_types) ? data.order_types.join(', ') : 'Not Set',
      status: Array.isArray(data?.order_types) && data.order_types.length > 0 ? 'success' : 'neutral',
      icon: <FaClipboardList />
    }
  ];

  return (
    <div className="enhanced-section-content">
      <div className="settings-grid">
        {settings.map((setting, idx) => (
          <div key={idx} className="setting-card">
            <div className="setting-icon">{setting.icon}</div>
            <div className="setting-content">
              <div className="setting-label">{setting.label}</div>
              <div className="setting-value">{setting.value}</div>
            </div>
            <span className={`badge ${setting.status}`}>
              {setting.status === 'success' ? <FaCheckCircle /> : <FaCircle />}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function BranchesSection({ data, businessType }) {
  return (
    <div className="enhanced-section-content">
      {data?.length ? (
        <div className="branches-grid">
          {data.map((b, idx) => (
            <div key={b.business_id || idx} className="branch-card">
              <div className="branch-content">
                <div className="branch-name">{b.businessName || b.business_name || b.outlet_name}</div>
                <div className="branch-code">{b.city}, {b.state}</div>
              </div>
              <div className="branch-status">
                <span className={`badge ${b.status ? 'success' : 'neutral'}`}>
                  {b.status ? 'Active' : 'Inactive'}
                </span>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="empty-state">
          <div className="empty-state-icon">
            <FaStore />
          </div>
          <div className="empty-state-text">No branches configured</div>
        </div>
      )}
    </div>
  );
}

function PaymentDetailsModal({ payment, orderData }) {
  if (!payment) return null;



  const orders = orderData || [];
  const relatedOrder = orders.find(order => order.order_id === payment.order_id);

  return (
    <div className="modal-overview-content">
      {/* Payment Information */}
      <div className="modal-section">
        <h4>PAYMENT INFORMATION</h4>
        <div className="modal-info-grid">
          <div className="modal-info-row">
            <span className="modal-label">Payment ID</span>
            <span className="modal-value">#{payment.id}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Order ID</span>
            <span className="modal-value">#{payment.order_id}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Payment Status</span>
            <span className="modal-value">
              <span className={`badge ${payment.status === 'success' ? 'success' : payment.status === 'pending' ? 'warning' : 'danger'}`}>
                {payment.status}
              </span>
            </span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Payment Method</span>
            <span className="modal-value">{payment.method}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Amount</span>
            <span className="modal-value">{toCurrency(payment.amount)}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">User ID</span>
            <span className="modal-value">{payment.user_id || '-'}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Email</span>
            <span className="modal-value">{relatedOrder?.email || relatedOrder?.customer_email || 'Not available in current data'}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Mobile Number</span>
            <span className="modal-value">{relatedOrder?.phone || relatedOrder?.mobile || relatedOrder?.customer_phone || 'Not available in current data'}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Transaction ID</span>
            <span className="modal-value">{payment.transaction_id || payment.txn_id || payment.razorpay_payment_id || payment.payment_id || '-'}</span>
          </div>
          <div className="modal-info-row">
            <span className="modal-label">Created At</span>
            <span className="modal-value">{formatDate(payment.created_at)}</span>
          </div>
        </div>
      </div>

      {/* Related Order Information */}
      {relatedOrder && (
        <div className="modal-section">
          <h4>RELATED ORDER INFORMATION</h4>
          <div className="modal-info-grid">
            <div className="modal-info-row">
              <span className="modal-label">Order Status</span>
              <span className="modal-value">
                <span className={`badge ${relatedOrder.status === 'success' || relatedOrder.status === 'completed' ? 'success' : relatedOrder.status === 'pending' || relatedOrder.status === 'processing' ? 'warning' : 'danger'}`}>
                  {relatedOrder.status || relatedOrder.order_status || 'N/A'}
                </span>
              </span>
            </div>
            <div className="modal-info-row">
              <span className="modal-label">Order Amount</span>
              <span className="modal-value">{toCurrency(relatedOrder.amount)}</span>
            </div>
            <div className="modal-info-row">
              <span className="modal-label">Customer ID</span>
              <span className="modal-value">{relatedOrder.user_id || relatedOrder.customer_id || '-'}</span>
            </div>
            <div className="modal-info-row">
              <span className="modal-label">Items Count</span>
              <span className="modal-value">{relatedOrder.items_count || relatedOrder.item_count || '-'}</span>
            </div>
            <div className="modal-info-row">
              <span className="modal-label">Delivery Address</span>
              <span className="modal-value">{relatedOrder.delivery_address || relatedOrder.address || '-'}</span>
            </div>
            <div className="modal-info-row">
              <span className="modal-label">Order Created</span>
              <span className="modal-value">{formatDate(relatedOrder.created_at)}</span>
            </div>
          </div>
        </div>
      )}


    </div>
  );
}

