import React, { useState, useEffect } from 'react';
import { AdminService } from '../../services/adminService';
import '../../../css/admin/DashboardOverview.css';
import '../../../css/admin/RoleDashboards.css';
import { FaCheckCircle, FaExclamationTriangle, FaSpinner, FaStore, FaTruck, FaFileAlt, FaClock } from 'react-icons/fa';
import { MdRefresh } from 'react-icons/md';

const KYCDashboard = () => {
  const [dashboardData, setDashboardData] = useState({
    pendingBusinessKYC: [],
    pendingPartnerKYC: [],
    verifiedBusinesses: [],
    verifiedPartners: [],
    kycStats: {}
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

      const data = await AdminService.getDashboardSnapshot();

      if (data.success) {
        const transformedData = {
          pendingBusinessKYC: [],
          pendingPartnerKYC: [],
          verifiedBusinesses: [],
          verifiedPartners: [],
          kycStats: {
            totalBusinesses: data.data?.businesses?.total_businesses || 0,
            activeBusinesses: data.data?.businesses?.active_businesses || 0,
            pendingBusinesses: (data.data?.businesses?.total_businesses || 0) - (data.data?.businesses?.paid_businesses || 0),
            totalPartners: 0, // Will be updated from summary data
            activePartners: data.data?.delivery?.available_drivers || 0
          }
        };

        setDashboardData(transformedData);
        setLastUpdated(new Date(data.data?.last_updated || Date.now()));

        // Fetch detailed KYC data
        try {
          const summaryData = await AdminService.getDashboardSummary();
          if (summaryData.success) {
            const allBusinesses = summaryData.business_list_metrics?.all_businesses || [];
            const partners = summaryData.delivery_partner_metrics?.partners_list || [];
            
            setDashboardData(prev => ({
              ...prev,
              pendingBusinessKYC: allBusinesses.filter(b => 
                b.status === 'Pending' || b.status === 'Inactive' || !b.verified
              ),
              verifiedBusinesses: allBusinesses.filter(b => 
                b.status === 'Active' && b.verified
              ),
              pendingPartnerKYC: partners.filter(p => 
                p.status === 'Pending' || !p.verified || !p.kyc_completed
              ),
              verifiedPartners: partners.filter(p => 
                p.status === 'Available' && p.verified && p.kyc_completed
              ),
              kycStats: {
                ...prev.kycStats,
                totalPartners: partners.length,
                pendingPartners: partners.filter(p => 
                  p.status === 'Pending' || !p.verified || !p.kyc_completed
                ).length
              }
            }));
          }
        } catch (summaryError) {
          console.warn('Failed to fetch KYC data:', summaryError);
        }
      }
    } catch (err) {
      setError(`Failed to load dashboard data: ${err.message}`);
      console.error('Dashboard error:', err);
    } finally {
      setLoading(false);
    }
  };

  const getPriorityColor = (priority) => {
    const colors = {
      high: '#f44336',
      medium: '#ff9800',
      low: '#4caf50'
    };
    return colors[priority] || '#666';
  };

  const getKYCStatus = (item) => {
    if (item.status === 'Active' && item.verified) return 'verified';
    if (item.status === 'Pending') return 'pending';
    return 'incomplete';
  };

  if (loading) {
    return (
      <div className="dashboard-loading">
        <FaSpinner className="loading-spinner" />
        <p>Loading KYC Dashboard...</p>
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
          <h2>KYC Verification Dashboard</h2>
          <p>
            KYC verification overview as of: <strong>{lastUpdated.toLocaleTimeString()}</strong>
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

      {/* KPI Cards - KYC Focus */}
      <div className="kpi-grid">
        <div className="kpi-cards pending-business">
          <div className="kpi-icon">
            <FaStore />
          </div>
          <div className="kpi-content">
            <h3>{dashboardData.pendingBusinessKYC.length || 0}</h3>
            <p>Pending Business KYC</p>
            <small>Need verification</small>
          </div>
        </div>

        <div className="kpi-cards verified-business">
          <div className="kpi-icon">
            <FaCheckCircle />
          </div>
          <div className="kpi-content">
            <h3>{dashboardData.verifiedBusinesses.length || 0}</h3>
            <p>Verified Businesses</p>
            <small>Total active</small>
          </div>
        </div>

        <div className="kpi-cards pending-partner">
          <div className="kpi-icon">
            <FaTruck />
          </div>
          <div className="kpi-content">
            <h3>{dashboardData.pendingPartnerKYC.length || 0}</h3>
            <p>Pending Partner KYC</p>
            <small>Need verification</small>
          </div>
        </div>

        <div className="kpi-cards verified-partner">
          <div className="kpi-icon">
            <FaCheckCircle />
          </div>
          <div className="kpi-content">
            <h3>{dashboardData.verifiedPartners.length || 0}</h3>
            <p>Verified Partners</p>
            <small>Ready to work</small>
          </div>
        </div>
      </div>

      {/* Pending Business KYC */}
      <div className="kyc-section">
        <h3>Pending Business KYC Verification</h3>
        {dashboardData.pendingBusinessKYC.length > 0 ? (
          <div className="kyc-table">
            <table>
              <thead>
                <tr>
                  <th>Business Name</th>
                  <th>Owner Name</th>
                  <th>Documents</th>
                  <th>Submitted</th>
                  <th>Priority</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {dashboardData.pendingBusinessKYC.map((business, index) => (
                  <tr key={index}>
                    <td>{business.name || business.business_name}</td>
                    <td>{business.owner_name || 'N/A'}</td>
                    <td>
                      <span className="doc-status">
                        {business.documents_uploaded ? 
                          <FaCheckCircle style={{ color: '#4caf50' }} /> : 
                          <FaExclamationTriangle style={{ color: '#ff9800' }} />
                        }
                        {business.documents_uploaded ? 'Uploaded' : 'Pending'}
                      </span>
                    </td>
                    <td>
                      {business.submitted_at ? 
                        new Date(business.submitted_at).toLocaleDateString() : 
                        'N/A'
                      }
                    </td>
                    <td>
                      <span 
                        className="priority-badge"
                        style={{ color: getPriorityColor('high') }}
                      >
                        High
                      </span>
                    </td>
                    <td>
                      <button className="action-btn review">Review</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>No pending business KYC applications</p>
        )}
      </div>

      {/* Pending Partner KYC */}
      <div className="kyc-section">
        <h3>Pending Delivery Partner KYC Verification</h3>
        {dashboardData.pendingPartnerKYC.length > 0 ? (
          <div className="kyc-table">
            <table>
              <thead>
                <tr>
                  <th>Partner Name</th>
                  <th>Phone</th>
                  <th>Documents</th>
                  <th>Background Check</th>
                  <th>Submitted</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {dashboardData.pendingPartnerKYC.map((partner, index) => (
                  <tr key={index}>
                    <td>{partner.name}</td>
                    <td>{partner.phone || 'N/A'}</td>
                    <td>
                      <span className="doc-status">
                        {partner.documents_uploaded ? 
                          <FaCheckCircle style={{ color: '#4caf50' }} /> : 
                          <FaExclamationTriangle style={{ color: '#ff9800' }} />
                        }
                        {partner.documents_uploaded ? 'Uploaded' : 'Pending'}
                      </span>
                    </td>
                    <td>
                      <span className={`bg-check ${partner.background_check_passed ? 'passed' : 'pending'}`}>
                        {partner.background_check_passed ? 'Passed' : 'Pending'}
                      </span>
                    </td>
                    <td>
                      {partner.kyc_submitted_at ? 
                        new Date(partner.kyc_submitted_at).toLocaleDateString() : 
                        'N/A'
                      }
                    </td>
                    <td>
                      <button className="action-btn review">Review</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>No pending partner KYC applications</p>
        )}
      </div>

      {/* Recent Verified */}
      <div className="kyc-section">
        <h3>Recently Verified</h3>
        <div className="verified-grid">
          <div className="verified-section">
            <h4>Businesses</h4>
            {dashboardData.verifiedBusinesses.slice(0, 3).map((business, index) => (
              <div key={index} className="verified-item">
                <FaCheckCircle style={{ color: '#4caf50' }} />
                <span>{business.name || business.business_name}</span>
                <small>Verified: {business.verified_at ? new Date(business.verified_at).toLocaleDateString() : 'Recently'}</small>
              </div>
            ))}
          </div>
          <div className="verified-section">
            <h4>Delivery Partners</h4>
            {dashboardData.verifiedPartners.slice(0, 3).map((partner, index) => (
              <div key={index} className="verified-item">
                <FaCheckCircle style={{ color: '#4caf50' }} />
                <span>{partner.name}</span>
                <small>Verified: {partner.verified_at ? new Date(partner.verified_at).toLocaleDateString() : 'Recently'}</small>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

export default KYCDashboard;
