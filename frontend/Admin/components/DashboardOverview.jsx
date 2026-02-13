import React, { useState, useEffect } from 'react';
import { AdminService } from '../services/adminService';
import '../../css/admin/DashboardOverview.css';
import { Tooltip } from 'antd';
import { InfoCircleOutlined } from '@ant-design/icons';
import {
  FaRupeeSign,
  FaBox,
  FaStore,
  FaUsers,
  FaChartLine,
  FaTruck,
  FaFileAlt,
  FaServer,
  FaCheckCircle,
  FaExclamationTriangle,
  FaSpinner,
  FaTimes
} from 'react-icons/fa';
import { MdRefresh } from 'react-icons/md';
import OrdersBreakdownChart from './charts/OrdersBreakdownChart';
import BusinessMetricsChart from './charts/BusinessMetricsChart';
import CustomerMetricsChart from './charts/CustomerMetricsChart';
import TopBusinessesRevenueChart from './charts/TopBusinessesRevenueChart';
import TopBusinessesOrdersChart from './charts/TopBusinessesOrdersChart';
import OrderStatusBreakdownChart from './charts/OrderStatusBreakdownChart';
import DeliveryPartnersChart from './charts/DeliveryPartnersChart';

// MetricInfoIcon component for professional tooltips
const MetricInfoIcon = ({ title, content }) => (
  <Tooltip
    title={
      <div style={{ maxWidth: 300 }}>
        <div style={{ fontWeight: 600, marginBottom: 8, color: '#1890ff' }}>
          {title}
        </div>
        <div style={{ fontSize: 12, lineHeight: '16px' }}>
          {content}
        </div>
      </div>
    }
    placement="topRight"
    overlayStyle={{ maxWidth: 350 }}
  >
    <InfoCircleOutlined
      style={{
        color: '#1890ff',
        fontSize: 14,
        cursor: 'help',
        marginLeft: 4
      }}
    />
  </Tooltip>
);

const DashboardOverview = () => {
  const [dashboardData, setDashboardData] = useState({
    platformSummary: {},
    recentOrders: [],
    businessStats: {},
    deliveryStats: {},
    // Summary data for detailed charts
    summaryData: {
      revenueMetrics: {},
      orderMetrics: {},
      deliveryPartners: [],
      orderStatusBreakdown: []
    }
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [modalData, setModalData] = useState(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [activeCustomerTab, setActiveCustomerTab] = useState('unique');
  const [activeModalCustomerTab, setActiveModalCustomerTab] = useState('unique');
  const [lastUpdated, setLastUpdated] = useState(new Date());

  useEffect(() => {
    // Fetch real data from database
    fetchDashboardData();
  }, []);

  const fetchDashboardData = async () => {
    try {
      setLoading(true);
      setError(null);

      // Add timeout to prevent infinite loading
      const timeoutPromise = new Promise((_, reject) => 
        setTimeout(() => reject(new Error('Request timeout')), 5000)
      );

      // Call the NEW lightweight endpoint with timeout
      const data = await Promise.race([
        AdminService.getDashboardSnapshot(),
        timeoutPromise
      ]);

      // The backend should return data matching your existing structure 
      // but calculated from the snapshot table
      if (data.success) {
        // Transform API data to component format with safe fallbacks
        const transformedData = {
          platformSummary: {
            totalRevenue: data.data?.revenue?.total_revenue || 0,
            totalOrders: data.data?.orders?.total_orders || 0,
            activeBusinesses: data.data?.businesses?.active_businesses || 0,
            uniqueCustomers: data.data?.customers?.unique_customers || 0,
            recentCustomers: data.data?.customers?.recent_customers_details?.length || 0,
            averageOrderValue: data.data?.revenue?.average_order_value || 0,
            activeDeliveryPartners: data.data?.delivery?.active_delivery_partners || 0
          },
          recentOrders: [], // Will be fetched from summary endpoint
          businessStats: {
            totalBusinessCount: data.data?.businesses?.total_businesses || 0,
            activeBusinessCount: data.data?.businesses?.active_businesses || 0,
            nonVerifiedCount: (data.data?.businesses?.total_businesses || 0) - (data.data?.businesses?.paid_businesses || 0),
            paymentPendingCount: 0
          },
          deliveryStats: {
            activePartners: data.data?.delivery?.available_drivers || 0,
            ordersInTransit: data.data?.orders?.active_orders || 0,
            completedToday: data.data?.orders?.completed_orders || 0,
            busyPartners: data.data?.delivery?.busy_drivers || 0
          },
          revenueByBusiness: [], // Will be fetched from summary endpoint
          ordersByBusiness: [], // Will be fetched from summary endpoint
          deliveryPartners: [], // Will be fetched from summary endpoint
          userAnalytics: {
            active_users: data.data?.customers?.active_users || 0,
            inactive_users: (data.data?.customers?.total_users || 0) - (data.data?.customers?.active_users || 0),
            total_users: data.data?.customers?.total_users || 0,
            unique_customers_details: [], // Will be fetched from summary endpoint
            recent_customers_details: [] // Will be fetched from summary endpoint
          },
          statusBreakdown: [], // Will be fetched from summary endpoint
          allBusinesses: [], // Will be fetched from summary endpoint
          // Add chart-specific data
          ordersData: data.data?.orders || {},
          businessesData: data.data?.businesses || {},
          customersData: data.data?.customers || {}
        };

        setDashboardData(transformedData);
        setLastUpdated(new Date(data.data?.last_updated || Date.now())); // Update timestamp from backend

        // Also fetch detailed data from summary endpoint for modal views
        try {
          const summaryData = await AdminService.getDashboardSummary();
          if (summaryData.success) {
            setDashboardData(prev => ({
              ...prev,
              recentOrders: summaryData.recent_orders || [],
              revenueByBusiness: summaryData.revenue_metrics?.business_revenue_list || [],
              ordersByBusiness: summaryData.order_metrics?.business_order_breakdown || [],
              deliveryPartners: summaryData.delivery_partner_metrics?.partners_list || [],
              userAnalytics: {
                ...prev.userAnalytics,
                unique_customers_details: summaryData.user_analytics?.unique_customers_details || [],
                recent_customers_details: summaryData.user_analytics?.recent_customers_details || []
              },
              platformSummary: {
                ...prev.platformSummary,
                recentCustomers: summaryData.user_analytics?.recent_customers_details?.length || 0
              },
              statusBreakdown: summaryData.debug_info?.status_breakdown || [],
              allBusinesses: summaryData.business_list_metrics?.all_businesses || [],
              // Store summary data for charts
              summaryData: {
                revenueMetrics: summaryData.revenue_metrics || {},
                orderMetrics: summaryData.order_metrics || {},
                deliveryPartners: summaryData.delivery_partner_metrics?.partners_list || [],
                orderStatusBreakdown: summaryData.debug_info?.status_breakdown || [],
                recentOrders: summaryData.recent_orders || []
              }
            }));
          }
        } catch (summaryError) {
          console.warn('Failed to fetch summary data for detailed views:', summaryError);
          // Don't fail the whole dashboard if summary fails
        }
      } else {
        throw new Error(data.message || 'API returned unsuccessful response');
      }
    } catch (err) {
      console.error('Dashboard error:', err);
      setError('Failed to load dashboard data. Please try again.');
      setLastUpdated(new Date());
    } finally {
      setLoading(false);
    }
  };

  const formatCurrency = (amount) => {
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR'
    }).format(amount);
  };

  const getStatusColor = (status) => {
    const statusLower = status?.toLowerCase() || '';
    const colors = {
      pending: '#ff9800',
      confirmed: '#2196f3',
      preparing: '#ff5722',
      ready: '#4caf50',
      delivered: '#8bc34a',
      cancelled: '#f44336',
      completed: '#4caf50',
      'in progress': '#2196f3',
      'on the way': '#ff9800'
    };
    return colors[statusLower] || '#666';
  };

  const getStatusBackgroundColor = (status) => {
    const statusLower = status?.toLowerCase() || '';
    const colors = {
      pending: 'rgba(255, 152, 0, 0.1)',
      confirmed: 'rgba(33, 150, 243, 0.1)',
      preparing: 'rgba(255, 87, 34, 0.1)',
      ready: 'rgba(76, 175, 80, 0.1)',
      delivered: 'rgba(139, 195, 74, 0.1)',
      cancelled: 'rgba(244, 67, 54, 0.1)',
      completed: 'rgba(76, 175, 80, 0.1)',
      'in progress': 'rgba(33, 150, 243, 0.1)',
      'on the way': 'rgba(255, 152, 0, 0.1)'
    };
    return colors[statusLower] || 'rgba(102, 102, 102, 0.1)';
  };

  const handleCardClick = (cardType, additionalData = null) => {
    let data = {};
    let title = '';

    switch (cardType) {
      case 'revenue-business':
        title = `${additionalData?.business_name || 'Business'} - Revenue Details`;
        const rawRev = additionalData?.raw_revenue || 0;
        const totalBizRev = dashboardData.platformSummary.totalRevenue || 1;
        data = {
          businessName: additionalData?.business_name || 'Unknown',
          revenue: additionalData?.revenue || formatCurrency(0),
          rawRevenue: rawRev,
          totalBusinessRevenue: totalBizRev,
          percentage: ((rawRev / totalBizRev) * 100).toFixed(2),
          metrics: {
            shareOfTotal: `${((rawRev / totalBizRev) * 100).toFixed(1)}% of total revenue`,
            formattedAmount: formatCurrency(rawRev)
          }
        };
        break;
      case 'orders-business':
        title = `${additionalData?.business_name || 'Business'} - Orders Details`;
        const bizOrders = additionalData?.total_orders || 0;
        const totalOrds = dashboardData.platformSummary.totalOrders || 1;
        data = {
          businessName: additionalData?.business_name || 'Unknown',
          totalOrders: bizOrders,
          recentOrderId: additionalData?.recent_order_id || 'N/A',
          totalPlatformOrders: totalOrds,
          percentage: ((bizOrders / totalOrds) * 100).toFixed(2),
          metrics: {
            shareOfTotal: `${((bizOrders / totalOrds) * 100).toFixed(1)}% of total orders`,
            avgOrderValue: formatCurrency(dashboardData.platformSummary.averageOrderValue || 0)
          }
        };
        break;
      case 'revenue':
        title = 'Revenue by Business';
        const totalRev = dashboardData.platformSummary.totalRevenue || 0;

        // Get top businesses by revenue
        const topBusinesses = dashboardData.revenueByBusiness?.slice(0, 10) || [];
        const maxRevenue = topBusinesses[0]?.raw_revenue || 1;

        data = {
          totalRevenue: totalRev,
          businesses: topBusinesses,
          maxRevenue: maxRevenue,
          breakdown: topBusinesses.map((business, index) => ({
            label: business.business_name,
            value: business.revenue,
            rawValue: business.raw_revenue,
            percentage: ((business.raw_revenue / totalRev) * 100).toFixed(1),
            color: `hsl(${(index * 40) % 360}, 70%, 50%)`
          })),
          orders: dashboardData.platformSummary.totalOrders,
          metrics: {
            avgRevenuePerOrder: totalRev && dashboardData.platformSummary.totalOrders ?
              formatCurrency(totalRev / dashboardData.platformSummary.totalOrders) : formatCurrency(0),
            totalBusinesses: topBusinesses.length,
            topBusiness: topBusinesses[0]?.business_name || 'N/A'
          }
        };
        break;
      case 'orders':
        title = 'Orders by Business';
        const totalOrders = dashboardData.platformSummary.totalOrders || 0;

        // Get top businesses by orders
        const topOrderBusinesses = dashboardData.ordersByBusiness?.slice(0, 10) || [];
        const maxOrders = topOrderBusinesses[0]?.total_orders || 1;

        data = {
          totalOrders: totalOrders,
          businesses: topOrderBusinesses,
          maxOrders: maxOrders,
          breakdown: topOrderBusinesses.map((business, index) => ({
            label: business.business_name,
            value: `${business.total_orders} orders`,
            rawValue: business.total_orders,
            percentage: ((business.total_orders / totalOrders) * 100).toFixed(1),
            color: `hsl(${(index * 40) % 360}, 70%, 50%)`
          })),
          averageValue: dashboardData.platformSummary.averageOrderValue,
          recentOrders: dashboardData.recentOrders.slice(0, 5),
          metrics: {
            totalBusinesses: topOrderBusinesses.length,
            topBusiness: topOrderBusinesses[0]?.business_name || 'N/A',
            avgOrdersPerBusiness: topOrderBusinesses.length > 0 ? Math.round(totalOrders / topOrderBusinesses.length) : 0
          }
        };
        break;
      case 'businesses':
        title = 'All Businesses';
        const totalBiz = dashboardData.businessStats.totalBusinessCount || 0;
        const activeBiz = dashboardData.businessStats.activeBusinessCount || 0;
        const unverifiedBiz = dashboardData.businessStats.nonVerifiedCount || 0;

        // Get all businesses
        const allBusinessesList = dashboardData.allBusinesses || [];
        console.log('All Businesses Data:', allBusinessesList);
        if (allBusinessesList.length > 0) {
          console.log('First Business Object:', allBusinessesList[0]);
        }

        data = {
          activeBusinesses: dashboardData.platformSummary.activeBusinesses,
          totalBusinesses: totalBiz,
          businesses: allBusinessesList,
          breakdown: allBusinessesList.map((business, index) => ({
            label: business.name || business.business_name || business.businessName || `Business ${index + 1}`,
            value: business.status || business.Status || 'Unknown',
            status: business.status || business.Status,
            color: (business.status === 'Active' || business.Status === 'Active') ? '#4CAF50' : '#FF9800'
          })),
          metrics: {
            activeCount: activeBiz,
            inactiveCount: unverifiedBiz,
            totalCount: totalBiz,
            activePercentage: totalBiz > 0 ? Math.round((activeBiz / totalBiz) * 100) : 0
          }
        };
        break;
      case 'customers':
        title = 'Customer Analytics';
        const totalCustomers = dashboardData.platformSummary.uniqueCustomers || 0;
        const totalCustomerOrders = dashboardData.platformSummary.totalOrders || 0;
        const avgOrderValue = dashboardData.platformSummary.averageOrderValue || 0;

        // Calculate customer metrics
        const newCustomersEstimate = Math.floor(totalCustomers * 0.3);
        const returningCustomersEstimate = totalCustomers - newCustomersEstimate;
        const avgOrdersPerCustomer = totalCustomers > 0 ? (totalCustomerOrders / totalCustomers).toFixed(1) : 0;
        const customerLifetimeValue = totalCustomers > 0 ? (dashboardData.platformSummary.totalRevenue / totalCustomers) : 0;

        data = {
          uniqueCustomers: totalCustomers,
          breakdown: [
            {
              label: 'New Customers',
              value: newCustomersEstimate,
              percentage: totalCustomers > 0 ? ((newCustomersEstimate / totalCustomers) * 100).toFixed(1) : 0
            },
            {
              label: 'Returning Customers',
              value: returningCustomersEstimate,
              percentage: totalCustomers > 0 ? ((returningCustomersEstimate / totalCustomers) * 100).toFixed(1) : 0
            },
          ],
          averageOrderValue: avgOrderValue,
          metrics: {
            totalOrders: totalCustomerOrders,
            avgOrdersPerCustomer: avgOrdersPerCustomer,
            customerLifetimeValue: customerLifetimeValue,
            activeCustomers: dashboardData.userAnalytics?.active_users || 0,
            inactiveCustomers: dashboardData.userAnalytics?.inactive_users || 0
          }
        };
        break;
      case 'aov':
        title = 'Average Order Value by Business';
        const platformAOV = dashboardData.platformSummary.averageOrderValue || 0;

        // Calculate AOV for each business
        const businessAOVList = (dashboardData.revenueByBusiness || []).map((business, index) => {
          const businessOrders = dashboardData.ordersByBusiness?.find(b => b.business_name === business.business_name);
          const orders = businessOrders?.total_orders || 0;
          const revenue = business.raw_revenue || 0;
          const aov = orders > 0 ? revenue / orders : 0;

          return {
            businessName: business.business_name,
            aov: aov,
            orders: orders,
            revenue: revenue,
            color: `hsl(${(index * 40) % 360}, 70%, 50%)`
          };
        }).filter(b => b.orders > 0).sort((a, b) => b.aov - a.aov);

        const maxAOV = businessAOVList[0]?.aov || 1;

        data = {
          averageOrderValue: platformAOV,
          businesses: businessAOVList,
          maxAOV: maxAOV,
          breakdown: businessAOVList.map((business) => ({
            label: business.businessName,
            value: business.aov,
            orders: business.orders,
            revenue: business.revenue,
            percentage: ((business.aov / maxAOV) * 100).toFixed(1),
            color: business.color
          })),
          totalRevenue: dashboardData.platformSummary.totalRevenue,
          totalOrders: dashboardData.platformSummary.totalOrders,
          metrics: {
            highestAOV: businessAOVList[0]?.businessName || 'N/A',
            lowestAOV: businessAOVList[businessAOVList.length - 1]?.businessName || 'N/A',
            totalBusinesses: businessAOVList.length
          }
        };
        break;
      case 'delivery':
        title = 'All Delivery Partners';
        const allPartners = dashboardData.deliveryPartners || [];

        data = {
          activePartners: dashboardData.platformSummary.activeDeliveryPartners,
          totalPartners: allPartners.length,
          partners: allPartners,
          breakdown: allPartners.map((partner, index) => ({
            label: partner.name || 'Unknown Partner',
            value: partner.status || 'Unknown',
            status: partner.status,
            rating: partner.average_rating || 'N/A',
            completedOrders: partner.total_completed_orders || 0,
            color: partner.status === 'Available' ? '#4CAF50' : '#FF9800'
          })),
          metrics: {
            availableCount: allPartners.filter(p => p.status === 'Available').length,
            busyCount: allPartners.filter(p => p.status === 'Busy').length,
            totalCompleted: allPartners.reduce((sum, p) => sum + (p.total_completed_orders || 0), 0)
          }
        };
        break;
      default:
        return;
    }

    setModalData({ title, data, type: cardType });
    setIsModalOpen(true);
  };

  const closeModal = () => {
    setIsModalOpen(false);
    setModalData(null);
  };

  if (loading) {
    return (
      <div className="dashboard-loading">
        <FaSpinner className="loading-spinner" />
        <p>Loading dashboard data...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="dashboard-error">
        <h3>Error Loading Dashboard</h3>
        <p>{error}</p>
        <button onClick={fetchDashboardData} className="retry-btn">
          <MdRefresh /> Retry
        </button>
      </div>
    );
  }

  return (
    <div className="dashboard-overview">
      {/* Header */}
      <div className="dashboard-header">
        <div>
          <h2>Dashboard Overview</h2>
          <p>
            Snapshot as of: <strong>{lastUpdated.toLocaleTimeString()}</strong>
          </p>
        </div>
        <button
          className="refresh-btn"
          onClick={fetchDashboardData}
          disabled={loading}
        >
          <MdRefresh className={loading ? 'spin' : ''} />
          {loading ? ' Refreshing...' : ' Refresh Data'}
        </button>
      </div>

      {/* KPI Cards */}
      <div className="kpi-grid">
        <div className="kpi-cards revenue" onClick={() => handleCardClick('revenue')}>
          <div className="kpi-icon">
            <FaRupeeSign />
          </div>
          <div className="kpi-content">
            <h3>{formatCurrency(dashboardData.platformSummary.totalRevenue || 0)}</h3>
            <p>Total Revenue</p>
          </div>
        </div>

        <div className="kpi-cards orders" onClick={() => handleCardClick('orders')}>
          <div className="kpi-icon">
            <FaBox />
          </div>
          <div className="kpi-content">
            <h3>{(dashboardData.platformSummary.totalOrders || 0).toLocaleString()}</h3>
            <p>Total Orders</p>
          </div>
        </div>

        <div className="kpi-cards businesses" onClick={() => handleCardClick('businesses')}>
          <div className="kpi-icon">
            <FaStore />
          </div>
          <div className="kpi-content">
            <h3>{dashboardData.platformSummary.activeBusinesses || 0}</h3>
            <p>Active Businesses</p>
          </div>
        </div>

        <div className="kpi-cards customers" onClick={() => handleCardClick('customers')}>
          <div className="kpi-icon">
            <FaUsers />
          </div>
          <div className="kpi-content">
            <div className="kpi-header">
              <h3>{(dashboardData.platformSummary.uniqueCustomers || 0).toLocaleString()}</h3>
            </div>
            <p>Unique Customers</p>

          </div>
        </div>

        <div className="kpi-cards aov" onClick={() => handleCardClick('aov')}>
          <div className="kpi-icon">
            <FaChartLine />
          </div>
          <div className="kpi-content">
            <h3>{formatCurrency(dashboardData.platformSummary.averageOrderValue || 0)}</h3>
            <p>Average Order Value</p>
          </div>
        </div>

        <div className="kpi-cards delivery" onClick={() => handleCardClick('delivery')}>
          <div className="kpi-icon">
            <FaTruck />
          </div>
          <div className="kpi-content">
            <h3>{dashboardData.platformSummary.activeDeliveryPartners || 0}</h3>
            <p>Active Delivery Partners</p>
          </div>
        </div>
      </div>

      {/* Dashboard Charts Grid */}
      <div className="dashboard-charts-grid" style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(400px, 1fr))',
        gap: '24px',
        marginBottom: '24px'
      }}>
        {/* Orders Breakdown Chart */}
        <OrdersBreakdownChart data={dashboardData.ordersData || {}} />

        {/* Business Metrics Chart */}
        <BusinessMetricsChart data={dashboardData.businessesData || {}} />

        {/* Customer Metrics Chart */}
        <CustomerMetricsChart data={dashboardData.customersData || {}} />
      </div>

      {/* Detailed Analytics Charts from Summary Data */}
      <div className="detailed-charts-section" style={{ marginBottom: '24px' }}>
        <h3 style={{ marginBottom: '20px', color: '#2c3e50' }}>Business Performance Analytics</h3>
        <div className="dashboard-charts-grid" style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(450px, 1fr))',
          gap: '24px'
        }}>
          {/* Top Businesses by Revenue */}
          <TopBusinessesRevenueChart data={dashboardData.summaryData?.revenueMetrics?.business_revenue_list || []} />

          {/* Top Businesses by Orders */}
          <TopBusinessesOrdersChart data={dashboardData.summaryData?.orderMetrics?.business_order_breakdown || []} />

          {/* Order Status Breakdown */}
          <OrderStatusBreakdownChart data={dashboardData.summaryData?.orderStatusBreakdown || []} />

          {/* Delivery Partners Status */}
          <DeliveryPartnersChart data={dashboardData.summaryData?.deliveryPartners || []} />
        </div>
      </div>

      {/* Power BI Style Widgets Grid */}
      <div className="widgets-container">
      </div>

      {/* Modal Popup */}
      {isModalOpen && modalData && (
        <div className="modal-overlay" onClick={closeModal}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>{modalData.title}</h2>
              <button className="modal-close" onClick={closeModal}>
                <FaTimes />
              </button>
            </div>
            <div className="modal-body">
              {modalData.type === 'revenue' && (
                <div className="modal-data">
                  <div className="modal-breakdown">
                    <h4>Revenue by Business (Top {modalData.data.breakdown?.length || 0})</h4>
                    {modalData.data.breakdown && modalData.data.breakdown.length > 0 ? (
                      <div className="modal-cards-grid">
                        {modalData.data.breakdown.map((item, index) => (
                          <div key={index} className="modal-business-card">
                            <div className="card-header">
                              <div className="card-title">{item.label}</div>
                              <div className="card-value">{item.value}</div>
                            </div>
                            <div className="card-progress">
                              <div
                                className="card-progress-fill"
                                style={{
                                  width: `${(item.rawValue / modalData.data.maxRevenue) * 100}%`,
                                  backgroundColor: item.color
                                }}
                              ></div>
                            </div>
                            <div className="card-percentage">{item.percentage}% of total</div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p style={{ textAlign: 'center', color: '#666', padding: '20px' }}>No business revenue data available</p>
                    )}
                  </div>
                  <div className="modal-additional">
                    <h4>Revenue Metrics</h4>
                    <table className="metrics-table">
                      <tbody>
                        <tr>
                          <th>Total Revenue</th>
                          <td>:</td>
                          <td>{formatCurrency(modalData.data.totalRevenue)}</td>
                        </tr>
                        <tr>
                          <th>Total Orders</th>
                          <td>:</td>
                          <td>{modalData.data.orders?.toLocaleString() || 0}</td>
                        </tr>
                        <tr>
                          <th>Avg Revenue per Order</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.avgRevenuePerOrder}</td>
                        </tr>
                        <tr>
                          <th>Total Businesses</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.totalBusinesses || 0}</td>
                        </tr>
                        <tr>
                          <th>Top Business</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.topBusiness}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {modalData.type === 'orders' && (
                <div className="modal-data">
                  <div className="modal-breakdown">
                    <h4>Orders by Business (Top {modalData.data.breakdown?.length || 0})</h4>
                    {modalData.data.breakdown && modalData.data.breakdown.length > 0 ? (
                      <div className="modal-cards-grid">
                        {modalData.data.breakdown.map((item, index) => (
                          <div key={index} className="modal-business-card">
                            <div className="card-header">
                              <div className="card-title">{item.label}</div>
                              <div className="card-value">{item.value}</div>
                            </div>
                            <div className="card-progress">
                              <div
                                className="card-progress-fill"
                                style={{
                                  width: `${(item.rawValue / modalData.data.maxOrders) * 100}%`,
                                  backgroundColor: item.color
                                }}
                              ></div>
                            </div>
                            <div className="card-percentage">{item.percentage}% of total</div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p style={{ textAlign: 'center', color: '#666', padding: '20px' }}>No order data available</p>
                    )}
                  </div>
                  <div className="modal-additional">
                    <h4>Order Metrics</h4>
                    <table className="metrics-table">
                      <tbody>
                        <tr>
                          <th>Total Orders</th>
                          <td>:</td>
                          <td>{modalData.data.totalOrders?.toLocaleString() || 0}</td>
                        </tr>
                        <tr>
                          <th>Average Order Value</th>
                          <td>:</td>
                          <td>{formatCurrency(modalData.data.averageValue || 0)}</td>
                        </tr>
                        <tr>
                          <th>Total Businesses</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.totalBusinesses || 0}</td>
                        </tr>
                        <tr>
                          <th>Top Business</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.topBusiness}</td>
                        </tr>
                        <tr>
                          <th>Avg Orders per Business</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.avgOrdersPerBusiness || 0}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  {modalData.data.recentOrders && modalData.data.recentOrders.length > 0 && (
                    <div className="modal-recent-orders">
                      <h4>Recent Orders</h4>
                      {modalData.data.recentOrders.map((order, index) => (
                        <div key={index} className="recent-order-item">
                          <span>#{order.order_id}</span>
                          <span>{order.business_name}</span>
                          <span className="order-status">{order.status}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {modalData.type === 'businesses' && (
                <div className="modal-data">
                  <div className="modal-breakdown">
                    <h4>All Businesses ({modalData.data.breakdown?.length || 0})</h4>
                    {modalData.data.breakdown && modalData.data.breakdown.length > 0 ? (
                      <div className="modal-cards-grid">
                        {modalData.data.breakdown.map((item, index) => (
                          <div key={index} className="modal-business-card">
                            <div className="card-header">
                              <div className="card-title">{item.label}</div>
                              <div
                                className="card-value"
                                style={{
                                  color: item.color,
                                  background: `${item.color}15`,
                                  borderColor: `${item.color}30`
                                }}
                              >
                                {item.value}
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p style={{ textAlign: 'center', color: '#666', padding: '20px' }}>No business data available</p>
                    )}
                  </div>
                  <div className="modal-additional">
                    <h4>Business Metrics</h4>
                    <table className="metrics-table">
                      <tbody>
                        <tr>
                          <th>Total Businesses</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.totalCount || 0}</td>
                        </tr>
                        <tr>
                          <th>Active Businesses</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.activeCount || 0}</td>
                        </tr>
                        <tr>
                          <th>Inactive Businesses</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.inactiveCount || 0}</td>
                        </tr>
                        <tr>
                          <th>Active Rate</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.activePercentage || 0}%</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {modalData.type === 'customers' && (
                <div className="modal-data">
                  <div className="modal-tabs">
                    <button
                      className={`modal-tab ${activeModalCustomerTab === 'unique' ? 'active' : ''}`}
                      onClick={() => setActiveModalCustomerTab('unique')}
                    >
                      Unique Customers ({modalData.data.uniqueCustomers?.toLocaleString() || 0})
                      <MetricInfoIcon
                        title="Unique Customers"
                        content={
                          <div>
                            <strong>Definition:</strong> Users who have actually purchased items
                            <br /><br />
                            <strong>Criteria:</strong> At least one completed/delivered order
                            <br /><br />
                            <strong>Business Value:</strong> Revenue-generating customer base
                            <br /><br />
                            <strong>Current:</strong> {modalData.data.uniqueCustomers?.toLocaleString() || 0} customers
                          </div>
                        }
                      />
                    </button>
                    <button
                      className={`modal-tab ${activeModalCustomerTab === 'recent' ? 'active' : ''}`}
                      onClick={() => setActiveModalCustomerTab('recent')}
                    >
                      Recent Registrations ({dashboardData.platformSummary.recentCustomers || 0})
                      <MetricInfoIcon
                        title="Recent Registrations"
                        content={
                          <div>
                            <strong>Definition:</strong> New users who signed up recently
                            <br /><br />
                            <strong>Criteria:</strong> New user registrations within the recent time period
                            <br /><br />
                            <strong>Business Value:</strong> Shows acquisition momentum
                            <br /><br />
                            <strong>Current:</strong> {dashboardData.platformSummary.recentCustomers || 0} new users
                          </div>
                        }
                      />
                    </button>
                  </div>

                  {activeModalCustomerTab === 'unique' && (
                    <div className="modal-customer-section">
                      <div className="modal-main-stat">
                        <h3>{modalData.data.uniqueCustomers?.toLocaleString()}</h3>
                        <p>Total Unique Customers</p>
                      </div>
                      <div className="modal-breakdown">
                        <h4>Customer Breakdown</h4>
                        {modalData.data.breakdown.map((item, index) => (
                          <div key={index} className="breakdown-row">
                            <div className="breakdown-info">
                              <span className="breakdown-label">{item.label}</span>
                              <span className="breakdown-value">{item.value?.toLocaleString()}</span>
                            </div>
                            <div className="breakdown-progress">
                              <div className="progress-bar">
                                <div
                                  className="progress-fill"
                                  style={{
                                    width: `${item.percentage}%`,
                                    backgroundColor: index === 0 ? '#4CAF50' : '#2196F3'
                                  }}
                                ></div>
                              </div>
                              <span className="breakdown-percentage">{item.percentage}%</span>
                            </div>
                          </div>
                        ))}
                      </div>
                      <div className="modal-customer-list">
                        <h4>Customer Details (Top 50)</h4>
                        <div className="customer-table">
                          <div className="table-header">
                            <div className="col-name">Name</div>
                            <div className="col-email">Email</div>
                            <div className="col-mobile">Mobile</div>
                            <div className="col-status">Status</div>
                            <div className="col-last-order">Last Order</div>
                          </div>
                          {dashboardData.userAnalytics?.unique_customers_details?.map((customer, index) => (
                            <div key={index} className="table-row">
                              <div className="col-name">{customer.name}</div>
                              <div className="col-email">{customer.email}</div>
                              <div className="col-mobile">{customer.mobile}</div>
                              <div className="col-status">
                                <span className={`status-badge ${customer.is_active?.toLowerCase() || 'inactive'}`}>
                                  {customer.is_active}
                                </span>
                              </div>
                              <div className="col-last-order">
                                {customer.last_order_date ? new Date(customer.last_order_date).toLocaleDateString() : 'No orders'}
                              </div>
                            </div>
                          )) || (
                              <p style={{ textAlign: 'center', color: '#666', padding: '20px' }}>No customer data available</p>
                            )}
                        </div>
                      </div>
                    </div>
                  )}

                  {activeModalCustomerTab === 'recent' && (
                    <div className="modal-customer-section">
                      <div className="modal-main-stat">
                        <h3>{dashboardData.platformSummary.recentCustomers}</h3>
                        <p>Recent Registrations (Last 7 Days)</p>
                      </div>
                      <div className="modal-customer-list">
                        <h4>Recent Customer Details</h4>
                        <div className="customer-table">
                          <div className="table-header">
                            <div className="col-name">Name</div>
                            <div className="col-email">Email</div>
                            <div className="col-mobile">Mobile</div>
                            <div className="col-status">Status</div>
                            <div className="col-registration">Registration Date</div>
                          </div>
                          {dashboardData.userAnalytics?.recent_customers_details?.map((customer, index) => (
                            <div key={index} className="table-row recent">
                              <div className="col-name">{customer.name}</div>
                              <div className="col-email">{customer.email}</div>
                              <div className="col-mobile">{customer.mobile}</div>
                              <div className="col-status">
                                <span className={`status-badge ${customer.is_active?.toLowerCase() || 'inactive'}`}>
                                  {customer.is_active}
                                </span>
                              </div>
                              <div className="col-registration">
                                {customer.registration_date ? new Date(customer.registration_date).toLocaleDateString() : 'Unknown'}
                              </div>
                            </div>
                          )) || (
                              <p style={{ textAlign: 'center', color: '#666', padding: '20px' }}>No recent registrations found</p>
                            )}
                        </div>
                      </div>
                    </div>
                  )}

                  <div className="modal-additional">
                    <h4>Customer Metrics</h4>
                    <table className="metrics-table">
                      <tbody>
                        <tr>
                          <th>Total Orders</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.totalOrders?.toLocaleString() || 0}</td>
                        </tr>
                        <tr>
                          <th>Average Orders per Customer</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.avgOrdersPerCustomer || 0}</td>
                        </tr>
                        <tr>
                          <th>Average Order Value</th>
                          <td>:</td>
                          <td>{formatCurrency(modalData.data.averageOrderValue)}</td>
                        </tr>
                        <tr>
                          <th>Customer Lifetime Value</th>
                          <td>:</td>
                          <td>{formatCurrency(modalData.data.metrics?.customerLifetimeValue || 0)}</td>
                        </tr>
                        <tr>
                          <th>Active Customers</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.activeCustomers?.toLocaleString() || 0}</td>
                        </tr>
                        <tr>
                          <th>Inactive Customers</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.inactiveCustomers?.toLocaleString() || 0}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {modalData.type === 'aov' && (
                <div className="modal-data">
                  <div className="modal-breakdown">
                    <h4>Average Order Value by Business ({modalData.data.breakdown?.length || 0})</h4>
                    {modalData.data.breakdown && modalData.data.breakdown.length > 0 ? (
                      <div className="modal-cards-grid">
                        {modalData.data.breakdown.map((item, index) => (
                          <div key={index} className="modal-business-card">
                            <div className="card-header">
                              <div className="card-title">{item.label}</div>
                              <div className="card-value">{formatCurrency(item.value)}</div>
                            </div>
                            <div className="card-progress">
                              <div
                                className="card-progress-fill"
                                style={{
                                  width: `${item.percentage}%`,
                                  backgroundColor: item.color
                                }}
                              ></div>
                            </div>
                            <div className="card-stats" style={{
                              display: 'flex',
                              justifyContent: 'space-between',
                              fontSize: '12px',
                              color: '#666',
                              marginTop: '8px'
                            }}>
                              <span>{item.orders} orders</span>
                              <span>{formatCurrency(item.revenue)}</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p style={{ textAlign: 'center', color: '#666', padding: '20px' }}>No AOV data available</p>
                    )}
                  </div>
                  <div className="modal-additional">
                    <h4>Platform Metrics</h4>
                    <table className="metrics-table">
                      <tbody>
                        <tr>
                          <th>Total Revenue</th>
                          <td>:</td>
                          <td>{formatCurrency(modalData.data.totalRevenue)}</td>
                        </tr>
                        <tr>
                          <th>Total Orders</th>
                          <td>:</td>
                          <td>{modalData.data.totalOrders?.toLocaleString() || 0}</td>
                        </tr>
                        <tr>
                          <th>Highest AOV Business</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.highestAOV}</td>
                        </tr>
                        <tr>
                          <th>Lowest AOV Business</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.lowestAOV}</td>
                        </tr>
                        <tr>
                          <th>Total Businesses</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.totalBusinesses || 0}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {modalData.type === 'delivery' && (
                <div className="modal-data">
                  <div className="modal-breakdown">
                    <h4>All Delivery Partners ({modalData.data.breakdown?.length || 0})</h4>
                    {modalData.data.breakdown && modalData.data.breakdown.length > 0 ? (
                      <div className="modal-cards-grid">
                        {modalData.data.breakdown.map((item, index) => (
                          <div key={index} className="modal-business-card">
                            <div className="card-header">
                              <div className="card-title">{item.label}</div>
                              <div
                                className="card-value"
                                style={{
                                  color: item.color,
                                  background: `${item.color}15`,
                                  borderColor: `${item.color}30`
                                }}
                              >
                                {item.status}
                              </div>
                            </div>
                            <div style={{
                              display: 'flex',
                              justifyContent: 'space-between',
                              fontSize: '12px',
                              color: '#666',
                              marginTop: '8px'
                            }}>
                              <span>⭐ {item.rating}</span>
                              <span>{item.completedOrders} orders</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p style={{ textAlign: 'center', color: '#666', padding: '20px' }}>No delivery partners available</p>
                    )}
                  </div>
                  <div className="modal-additional">
                    <h4>Delivery Metrics</h4>
                    <table className="metrics-table">
                      <tbody>
                        <tr>
                          <th>Total Partners</th>
                          <td>:</td>
                          <td>{modalData.data.totalPartners || 0}</td>
                        </tr>
                        <tr>
                          <th>Available</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.availableCount || 0}</td>
                        </tr>
                        <tr>
                          <th>Busy</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.busyCount || 0}</td>
                        </tr>
                        <tr>
                          <th>Total Completed Orders</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.totalCompleted || 0}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {modalData.type === 'revenue-business' && (
                <div className="modal-data">
                  <div className="modal-main-stat">
                    <h3>{modalData.data.revenue}</h3>
                    <p>{modalData.data.businessName}</p>
                  </div>
                  <div className="modal-breakdown">
                    <h4>Revenue Metrics</h4>
                    <div className="breakdown-row">
                      <div className="breakdown-info">
                        <span className="breakdown-label">Share of Total Revenue</span>
                        <span className="breakdown-value">{modalData.data.percentage}%</span>
                      </div>
                      <div className="breakdown-progress">
                        <div className="progress-bar">
                          <div
                            className="progress-fill"
                            style={{
                              width: `${modalData.data.percentage}%`,
                              backgroundColor: '#F55D00'
                            }}
                          ></div>
                        </div>
                        <span className="breakdown-percentage">{modalData.data.percentage}%</span>
                      </div>
                    </div>
                  </div>
                  <div className="modal-additional">
                    <h4>Business Revenue Details</h4>
                    <table className="metrics-table">
                      <tbody>
                        <tr>
                          <th>Business Revenue</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.formattedAmount}</td>
                        </tr>
                        <tr>
                          <th>Platform Total</th>
                          <td>:</td>
                          <td>{formatCurrency(modalData.data.totalBusinessRevenue)}</td>
                        </tr>
                        <tr>
                          <th>Share of Total</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.shareOfTotal}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {modalData.type === 'orders-business' && (
                <div className="modal-data">
                  <div className="modal-main-stat">
                    <h3>{modalData.data.totalOrders}</h3>
                    <p>{modalData.data.businessName} - Total Orders</p>
                  </div>
                  <div className="modal-breakdown">
                    <h4>Order Metrics</h4>
                    <div className="breakdown-row">
                      <div className="breakdown-info">
                        <span className="breakdown-label">Share of Total Orders</span>
                        <span className="breakdown-value">{modalData.data.percentage}%</span>
                      </div>
                      <div className="breakdown-progress">
                        <div className="progress-bar">
                          <div
                            className="progress-fill"
                            style={{
                              width: `${modalData.data.percentage}%`,
                              backgroundColor: '#2196F3'
                            }}
                          ></div>
                        </div>
                        <span className="breakdown-percentage">{modalData.data.percentage}%</span>
                      </div>
                    </div>
                  </div>
                  <div className="modal-additional">
                    <h4>Business Order Details</h4>
                    <table className="metrics-table">
                      <tbody>
                        <tr>
                          <th>Business Orders</th>
                          <td>:</td>
                          <td>{modalData.data.totalOrders}</td>
                        </tr>
                        <tr>
                          <th>Platform Total</th>
                          <td>:</td>
                          <td>{modalData.data.totalPlatformOrders}</td>
                        </tr>
                        <tr>
                          <th>Recent Order ID</th>
                          <td>:</td>
                          <td>#{modalData.data.recentOrderId}</td>
                        </tr>
                        <tr>
                          <th>Share of Total</th>
                          <td>:</td>
                          <td>{modalData.data.metrics?.shareOfTotal}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default DashboardOverview;
