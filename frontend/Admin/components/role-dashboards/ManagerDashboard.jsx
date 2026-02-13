import React, { useState, useEffect } from 'react';
import { AdminService } from '../../services/adminService';
import '../../../css/admin/DashboardOverview.css';
import '../../../css/admin/RoleDashboards.css';
import { FaBox, FaStore, FaUsers, FaTruck, FaCheckCircle, FaExclamationTriangle, FaSpinner } from 'react-icons/fa';
import { MdRefresh } from 'react-icons/md';

const ManagerDashboard = () => {
  const [dashboardData, setDashboardData] = useState({
    businessStats: {},
    deliveryStats: {},
    recentOrders: [],
    businessPerformance: []
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(new Date());

  useEffect(() => {
    fetchDashboardData();
  }, []);

  const fetchDashboardData = async () => {
    try {
      setLoading(true);
      setError(null);
      
      console.log('ManagerDashboard: Fetching data using same method as SuperAdmin...');
      
      // Use exact same method as working DashboardOverview
      const data = await AdminService.getDashboardSnapshot();
      
      if (data && data.success) {
        console.log('ManagerDashboard: Real database data received:', data);
        // Use the data directly from database
        setDashboardData({
          businessStats: {
            totalBusinesses: data.data?.businesses?.total_businesses || 0,
            activeBusinesses: data.data?.businesses?.active_businesses || 0,
            pendingApproval: (data.data?.businesses?.total_businesses || 0) - (data.data?.businesses?.active_businesses || 0),
            totalRevenue: data.data?.revenue?.total_revenue || 0,
            monthlyGrowth: data.data?.businesses?.monthly_growth || 0
          },
          deliveryStats: {
            activePartners: data.data?.delivery?.available_drivers || 0,
            totalOrders: data.data?.orders?.total_orders || 0,
            completedOrders: data.data?.orders?.completed_orders || 0,
            averageRating: data.data?.delivery?.average_rating || 0
          },
          recentOrders: data.data?.recent_orders || [],
          businessPerformance: data.data?.top_businesses || []
        });
        setLastUpdated(new Date(data.data?.last_updated || Date.now()));
      } else {
        throw new Error(data.message || 'API returned unsuccessful response');
      }
    } catch (error) {
      console.error('ManagerDashboard: Error fetching data:', error);
      setError('Failed to load dashboard data');
    } finally {
      setLoading(false);
    }
  };

  const formatCurrency = (amount) => {
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR'
    }).format(amount || 0);
  };

  const handleRefresh = () => {
    setDashboardData(prev => ({ ...prev, loading: true }));
    fetchDashboardData();
  };

  if (loading) {
    return (
      <div className="dashboard-loading">
        <FaSpinner className="loading-spinner" />
        <p>Loading Manager Dashboard...</p>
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
          <h2>Manager Dashboard</h2>
          <p>
            Business operations overview as of: <strong>{lastUpdated.toLocaleTimeString()}</strong>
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

      {/* KPI Cards - Manager Focus */}
      <div className="kpi-grid">
        <div className="kpi-cards businesses">
          <div className="kpi-icon">
            <FaStore />
          </div>
          <div className="kpi-content">
            <h3>{dashboardData.businessStats.activeBusinesses || 0}</h3>
            <p>Active Businesses</p>
            <small>Total: {dashboardData.businessStats.totalBusinesses || 0}</small>
          </div>
        </div>

        <div className="kpi-cards orders">
          <div className="kpi-icon">
            <FaBox />
          </div>
          <div className="kpi-content">
            <h3>{(dashboardData.deliveryStats.totalOrders || 0).toLocaleString()}</h3>
            <p>Total Orders</p>
            <small>Completed: {dashboardData.deliveryStats.completedOrders || 0}</small>
          </div>
        </div>

        <div className="kpi-cards delivery">
          <div className="kpi-icon">
            <FaTruck />
          </div>
          <div className="kpi-content">
            <h3>{dashboardData.deliveryStats.activePartners || 0}</h3>
            <p>Available Delivery Partners</p>
            <small>Average Rating: {dashboardData.deliveryStats.averageRating || 0}</small>
          </div>
        </div>

        <div className="kpi-cards revenue">
          <div className="kpi-icon">
            <FaCheckCircle />
          </div>
          <div className="kpi-content">
            <h3>{formatCurrency(dashboardData.businessStats.totalRevenue || 0)}</h3>
            <p>Total Revenue</p>
            <small>Growth: +{dashboardData.businessStats.monthlyGrowth || 0}%</small>
          </div>
        </div>
      </div>

      {/* Business Performance Table */}
      <div className="manager-section">
        <h3>Top Performing Businesses</h3>
        {dashboardData.businessPerformance.length > 0 ? (
          <div className="business-performance-table">
            <table>
              <thead>
                <tr>
                  <th>Business Name</th>
                  <th>Revenue</th>
                  <th>Growth</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {dashboardData.businessPerformance.map((business, index) => (
                  <tr key={index}>
                    <td>{business.business_name}</td>
                    <td>{business.revenue}</td>
                    <td className="positive">+{business.growth || 0}%</td>
                    <td><span className="status-badge active">Active</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>No business performance data available</p>
        )}
      </div>

      {/* Recent Orders */}
      <div className="manager-section">
        <h3>Recent Orders</h3>
        {dashboardData.recentOrders.length > 0 ? (
          <div className="recent-orders-grid">
            {dashboardData.recentOrders.slice(0, 6).map((order, index) => (
              <div key={index} className="order-card">
                <div className="order-header">
                  <span className="order-id">#{order.order_id}</span>
                  <span className="order-status">{order.status}</span>
                </div>
                <div className="order-details">
                  <p className="business-name">{order.business_name}</p>
                  <p className="order-amount">{formatCurrency(order.amount || 0)}</p>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p>No recent orders available</p>
        )}
      </div>
    </div>
  );
};

export default ManagerDashboard;
