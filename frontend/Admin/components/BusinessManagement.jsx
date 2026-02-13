import React, { useState, useEffect } from 'react';
import { AdminService } from '../services/adminService';
import '../../css/admin/BusinessManagement.css';
import {
  FaStore,
  FaEye,
  FaCheckCircle,
  FaTimesCircle,
  FaMoneyBillWave,
  FaTrash,
  FaSpinner,
  FaSearch,
  FaFilter,
  FaTimes,
  FaSave,
  FaChevronLeft,
  FaChevronRight,
  FaChevronDown,
  FaExclamationTriangle
} from 'react-icons/fa';
import { MdRefresh } from 'react-icons/md';

const BusinessManagement = () => {
  const [businesses, setBusinesses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filters, setFilters] = useState({
    status: '',
    business_type: '',
    search: '',
    page: 1,
    limit: 20
  });
  const [pagination, setPagination] = useState({});
  const [selectedBusiness, setSelectedBusiness] = useState(null);
  const [showActionModal, setShowActionModal] = useState(false);
  const [actionType, setActionType] = useState('');
  const [updating, setUpdating] = useState(false);
  const [showDetailsModal, setShowDetailsModal] = useState(false);
  const [editingBusiness, setEditingBusiness] = useState(null);
  const [businessDetails, setBusinessDetails] = useState({});
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [statusDropdownOpen, setStatusDropdownOpen] = useState(false);
  const [activeTab, setActiveTab] = useState('details'); // 'details' or 'orders'

  useEffect(() => {
    fetchBusinesses();
  }, [filters]);

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (dropdownOpen && !event.target.closest('.custom-dropdown')) {
        setDropdownOpen(false);
      }
      if (statusDropdownOpen && !event.target.closest('.status-dropdown')) {
        setStatusDropdownOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [dropdownOpen, statusDropdownOpen]);

  const fetchBusinesses = async () => {
    try {
      setLoading(true);
      setError(null);

      // Fetch real data from admin API
      const response = await AdminService.getAllBusinesses(filters);

      setBusinesses(response.businesses);
      setPagination(response.pagination);
    } catch (err) {
      setError('Failed to fetch businesses');
      console.error('Businesses fetch error:', err);

      // Fallback to mock data if API fails
      const mockResponse = {
        success: true,
        message: "Business data retrieved successfully",
        pagination: {
          total_businesses: 150,
          current_page: 1,
          per_page: 20,
          total_pages: 8,
          has_next_page: true,
          has_prev_page: false
        },
        businesses: [
          {
            business_id: "KIR147712008250306",
            businessName: "FUSION STREAT",
            businessType: "R02",
            business_type_name: "Food_and_Beverage",
            status: "Active",
            payment_status: "Paid",
            created_at: "2025-08-20T10:23:55Z",
            address: "Sri City, Andhra Pradesh",
            businessNumber: "+91-8309600396",
            businessEmail: "fusion@kirazee.com",
            total_orders: 245,
            total_revenue: 15750.50
          },
          {
            business_id: "KIR147712008250351",
            businessName: "DILLI GALLI",
            businessType: "R02",
            business_type_name: "Food_and_Beverage",
            status: "Active",
            payment_status: "Pending",
            created_at: "2025-08-20T10:25:30Z",
            address: "Sri City, Andhra Pradesh",
            businessNumber: "+91-8309600397",
            businessEmail: "dilli@kirazee.com",
            total_orders: 156,
            total_revenue: 8920.25
          },
          {
            business_id: "KIR1477220250826162337",
            businessName: "RK Supermarket",
            businessType: "R01",
            business_type_name: "Retail_and_Wholesale",
            status: "Inactive",
            payment_status: "Pending",
            created_at: "2025-08-15T14:30:00Z",
            address: "Sri City, Andhra Pradesh",
            businessNumber: "+91-8309600398",
            businessEmail: "rk@kirazee.com",
            total_orders: 89,
            total_revenue: 4560.75
          }
        ]
      };

      setBusinesses(mockResponse.businesses);
      setPagination(mockResponse.pagination);
    } finally {
      setLoading(false);
    }
  };

  const handleFilterChange = (field, value) => {
    setFilters(prev => ({
      ...prev,
      [field]: value,
      page: 1 // Reset to first page when filters change
    }));
  };

  const handleViewDetails = (business) => {
    setEditingBusiness(business);
    setActiveTab('details'); // Reset to details tab
    setBusinessDetails({
      businessName: business.businessName || '',
      businessEmail: business.businessEmail || '',
      businessNumber: business.businessNumber || '',
      address: business.address || '',
      city: business.city || '',
      state: business.state || '',
      pincode: business.pincode || '',
      business_type_name: business.businessCategory || '',
      businessType: business.businessType || '',
      status: business.status || '',
      payment_status: business.payment_status || '',
      level: business.level || '',
      master: business.master || '',
      is_master: business.is_master || false,
      has_subs: business.has_subs || false,
      total_orders: business.total_orders || 0,
      total_revenue: business.total_revenue || 0,
      revenue_by_status: business.revenue_by_status || {},
      // Financial details mapping
      owner_pan: business.financial_details?.owner_pan || '',
      gstin: business.financial_details?.gstin || '',
      ifsc_code: business.financial_details?.ifsc_code || '',
      account_number: business.financial_details?.account_number || '',
      razor_pay_key_id: business.financial_details?.razor_pay_key_id || '',
      razor_pay_key_code: business.financial_details?.razor_pay_key_code || '',
      razor_webhook_secret: business.financial_details?.razor_webhook_secret || '',
      fssai_certification_number: business.financial_details?.fssai_certification_number || '',
      financial_created_at: business.financial_details?.financial_created_at || '',
      financial_updated_at: business.financial_details?.financial_updated_at || '',
      has_financial_data: business.financial_details?.has_financial_data || false
    });
    setShowDetailsModal(true);
  };

  const handleBusinessDetailsChange = (field, value) => {
    setBusinessDetails(prev => ({
      ...prev,
      [field]: value
    }));
  };

  const handleSaveBusinessDetails = async () => {
    if (!editingBusiness) return;

    try {
      setUpdating(true);

      // Call API to update business details
      await AdminService.updateBusinessDetails(editingBusiness.business_id, businessDetails);

      // Update local state
      setBusinesses(prev => prev.map(b =>
        b.business_id === editingBusiness.business_id
          ? { ...b, ...businessDetails }
          : b
      ));

      setShowDetailsModal(false);
      setEditingBusiness(null);
      setBusinessDetails({});
    } catch (error) {
      console.error('Failed to update business details:', error);
    } finally {
      setUpdating(false);
    }
  };

  const handleCloseDetailsModal = () => {
    setShowDetailsModal(false);
    setEditingBusiness(null);
    setBusinessDetails({});
  };

  const handleBusinessAction = async (business, action) => {
    setSelectedBusiness(business);
    setActionType(action);
    setShowActionModal(true);
  };

  const confirmAction = async () => {
    if (!selectedBusiness || !actionType) return;

    try {
      setUpdating(true);

      switch (actionType) {
        case 'activate': {
          const res = await AdminService.updateBusinessStatus(selectedBusiness.business_id, 'activate');
          setBusinesses(prev => prev.map(b =>
            b.business_id === selectedBusiness.business_id
              ? { ...b, status: (res && res.current_status) || 'Active', status_code: (res && res.current_status_code) ?? b.status_code }
              : b
          ));
          break;
        }
        case 'deactivate': {
          const res = await AdminService.updateBusinessStatus(selectedBusiness.business_id, 'deactivate');
          setBusinesses(prev => prev.map(b =>
            b.business_id === selectedBusiness.business_id
              ? { ...b, status: (res && res.current_status) || 'Deactivated', status_code: (res && res.current_status_code) ?? b.status_code }
              : b
          ));
          break;
        }
        case 'mark_paid':
          await AdminService.updateBusinessPaymentStatus(selectedBusiness.business_id, 'Paid');
          setBusinesses(prev => prev.map(b =>
            b.business_id === selectedBusiness.business_id
              ? { ...b, payment_status: 'Paid' }
              : b
          ));
          break;
        case 'delete':
          await AdminService.deactivateBusiness(selectedBusiness.business_id);
          setBusinesses(prev => prev.filter(b => b.business_id !== selectedBusiness.business_id));
          break;
        default:
          break;
      }

      setShowActionModal(false);
      setSelectedBusiness(null);
      setActionType('');
    } catch (err) {
      console.error('Action failed:', err);
      setError(`Failed to ${actionType} business`);
    } finally {
      setUpdating(false);
    }
  };

  const getStatusColor = (status) => {
    return AdminService.getStatusColor(status);
  };

  const formatCurrency = (amount) => {
    return AdminService.formatCurrency(amount);
  };

  const formatDate = (dateString) => {
    return AdminService.formatDate(dateString);
  };

  const formatPhoneNumber = (phoneNumber) => {
    if (!phoneNumber) return '';
    // Remove all non-digit characters and country code
    return phoneNumber.replace(/\D/g, '').replace(/^91/, '');
  };

  if (loading) {
    return (
      <div className="business-management-loading">
        <FaSpinner className="loading-spinner" />
        <p>Loading businesses...</p>
      </div>
    );
  }

  return (
    <div className="business-management">
      {/* Header */}
      <div className="business-management-header">
        <h2>
          {/* <FaStore className="header-icon" /> */}
          Business Management
        </h2>
        <button className="refresh-btn" onClick={fetchBusinesses}>
          Refresh
        </button>
      </div>

      {/* Error Display */}
      {error && (
        <div className="error-message">
          <FaExclamationTriangle className="error-icon" />
          <span>{error}</span>
          <button onClick={() => setError(null)}><FaTimes /></button>
        </div>
      )}

      {/* Businesses Grid */}
      <div className="businesses-grid">
        {businesses.map((business) => (
          <div key={business.business_id} className="business-card">
            {/* Business Header with Name and Status */}
            <div className="business-header">
              <div className="business-title">
                <h3 className="business-name">{business.businessName}</h3>
                <span
                  className={`status-badge ${business.status.toLowerCase()}`}
                >
                  {business.status.toUpperCase()}
                </span>
              </div>
              <div className="business-meta">

              </div>
            </div>

            {/* Business Details */}
            <div className="business-info-grid">

              <div className="info-item">
                <span className="info-label">Category:</span>
                <span className="info-value">{business.businessCategory}</span>
              </div>

              <div className="info-item">
                <span className="info-label">Created:</span>
                <span className="info-value">{formatDate(business.created_at)}</span>
              </div>
              <div className="info-item">
                <span className="info-label">Level:</span>
                <span className="info-value">
                  {business.level} {business.is_master && '(Master)'}
                  {business.has_subs && ` (${business.has_subs ? 'Has Subs' : 'No Subs'})`}
                </span>
              </div>
            </div>

            {/* Enhanced Stats Section */}
            <div className="business-stats-enhanced">
              <div className="stat-item">
                <div className="stat-label">Total Orders</div>
                <div className="stat-value">{business.total_orders}</div>
              </div>
              <div className="stat-item">
                <div className="stat-label">Total Revenue</div>
                <div className="stat-value">{formatCurrency(business.total_revenue)}</div>
              </div>
            </div>

            {/* Order Status Breakdown */}
            {business.revenue_by_status && Object.keys(business.revenue_by_status).length > 0 && (
              <div className="order-status-breakdown">
                <h4>Order Status Breakdown</h4>
                <div className="status-grid">
                  {Object.entries(business.revenue_by_status).map(([status, data]) => (
                    <div key={status} className="status-item">
                      <span className="status-name">{status}</span>
                      <span className="status-orders">{data.order_count} orders</span>
                      <span className="status-revenue">{formatCurrency(data.revenue)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Action Buttons */}
            <div className="business-actions-row">
              <button
                className="action-button primary"
                onClick={() => handleViewDetails(business)}
              >
                View Details
              </button>
              {(business.status_code === 1 || business.status === 'Active') ? (
                <button
                  className="action-button warning"
                  onClick={() => handleBusinessAction(business, 'deactivate')}
                >
                  Deactivate
                </button>
              ) : (
                <button
                  className="action-button success"
                  onClick={() => handleBusinessAction(business, 'activate')}
                >
                  Activate
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Pagination */}
      {pagination.total_pages > 1 && (
        <div className="pagination">
          <button
            disabled={!pagination.has_prev_page}
            onClick={() => handleFilterChange('page', filters.page - 1)}
          >
            <FaChevronLeft /> Previous
          </button>

          <span className="page-info">
            Page {pagination.current_page} of {pagination.total_pages}
            ({pagination.total_businesses} total businesses)
          </span>

          <button
            disabled={!pagination.has_next_page}
            onClick={() => handleFilterChange('page', filters.page + 1)}
          >
            Next <FaChevronRight />
          </button>
        </div>
      )}

      {/* Action Confirmation Modal */}
      {showActionModal && selectedBusiness && (
        <div className="modal-overlay">
          <div className="action-modal-modern">
            {/* Modal Header */}
            <div className="modal-header-modern">
              <div className="modal-title-section">
                <div className="modal-icon">
                  <FaExclamationTriangle />
                </div>
                <h3>Confirm Action</h3>
              </div>
              <button
                className="close-btn-modern"
                onClick={() => setShowActionModal(false)}
              >
                <FaTimes />
              </button>
            </div>

            {/* Modal Content */}
            <div className="modal-content-modern">
              <div className="confirmation-message">
                <p>Are you sure you want to <span className="action-highlight">{actionType.replace('_', ' ')}</span> this business?</p>
              </div>

              <div className="business-summary-modern">
                <div className="summary-item">
                  <span className="summary-label">Business Name</span>
                  <span className="summary-value">{selectedBusiness.businessName}</span>
                </div>
                <div className="summary-item">
                  <span className="summary-label">Business ID</span>
                  <span className="summary-value">{selectedBusiness.business_id}</span>
                </div>
                <div className="summary-item">
                  <span className="summary-label">Current Status</span>
                  <span className={`summary-value status-badge ${selectedBusiness.status.toLowerCase()}`}>{selectedBusiness.status}</span>
                </div>
                <div className="summary-item">
                  <span className="summary-label">Payment Status</span>
                  <span className={`summary-value status-badge ${selectedBusiness.payment_status.toLowerCase()}`}>{selectedBusiness.payment_status}</span>
                </div>
              </div>
            </div>

            {/* Modal Actions */}
            <div className="modal-actions-modern">
              <button
                className="btn-cancel-modern"
                onClick={() => setShowActionModal(false)}
                disabled={updating}
              >
                Cancel
              </button>
              <button
                className="btn-confirm-modern"
                onClick={confirmAction}
                disabled={updating}
              >
                {updating ? (
                  <>
                    <FaSpinner className="spin" />
                    Processing...
                  </>
                ) : (
                  <>
                    <FaCheckCircle />
                    Confirm
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Business Details Modal */}
      {showDetailsModal && editingBusiness && (
        <div className="modal-overlay">
          <div className="details-modal-modern">
            {/* Fixed Header */}
            <div className="modal-header-fixed">
              <div className="modal-title-section">
                <div className="modal-icon business-icon">
                  <FaStore />
                </div>
                <div className="title-info">
                  <h3>Business Details</h3>
                  <span className="business-name">{editingBusiness.businessName}</span>
                </div>
              </div>
              <button
                className="close-btn-modern"
                onClick={handleCloseDetailsModal}
              >
                <FaTimes />
              </button>
            </div>

            {/* Tabs */}
            <div className="modal-tabs">
              <button
                className={`modal-tab ${activeTab === 'details' ? 'active' : ''}`}
                onClick={() => setActiveTab('details')}
              >
                Business Details
              </button>
              <button
                className={`modal-tab ${activeTab === 'orders' ? 'active' : ''}`}
                onClick={() => setActiveTab('orders')}
              >
                Revenue Analytics
              </button>
            </div>

            {/* Scrollable Content */}
            <div className="modal-content-scrollable">
              <div className="details-form-modern">

                {/* Business Details Tab */}
                {activeTab === 'details' && (
                  <>
                    {/* Basic Information */}
                    <div className="form-section">
                      <h4>Basic Information</h4>
                      <div className="form-grid">
                        <div className="form-group">
                          <label>Business Name</label>
                          <input
                            type="text"
                            value={businessDetails.businessName}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                        <div className="form-group">
                          <label>Business ID</label>
                          <input
                            type="text"
                            value={editingBusiness.business_id}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                        <div className="form-group">
                          <label>Business Type</label>
                          <input
                            type="text"
                            value={businessDetails.business_type_name}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                        <div className="form-group">
                          <label>Email</label>
                          <input
                            type="email"
                            value={businessDetails.businessEmail}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                        <div className="form-group">
                          <label>Phone Number</label>
                          <input
                            type="tel"
                            value={businessDetails.businessNumber}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                      </div>
                    </div>

                    {/* Address Information */}
                    <div className="form-section">
                      <h4>Address Information</h4>
                      <div className="form-grid">
                        <div className="form-group full-width">
                          <label>Address</label>
                          <textarea
                            value={businessDetails.address}
                            disabled
                            className="disabled-field"
                            rows="3"
                          />
                        </div>
                        <div className="form-group">
                          <label>City</label>
                          <input
                            type="text"
                            value={businessDetails.city}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                        <div className="form-group">
                          <label>State</label>
                          <input
                            type="text"
                            value={businessDetails.state}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                        <div className="form-group">
                          <label>Pincode</label>
                          <input
                            type="text"
                            value={businessDetails.pincode}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                      </div>
                    </div>

                    {/* Business Hierarchy */}
                    <div className="form-section">
                      <h4>Business Hierarchy</h4>
                      <div className="form-grid">
                        <div className="form-group">
                          <label>Business Level</label>
                          <input
                            type="text"
                            value={editingBusiness.level}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                        <div className="form-group">
                          <label>Master Business</label>
                          <input
                            type="text"
                            value={editingBusiness.master || 'None'}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                        <div className="form-group">
                          <label>Is Master</label>
                          <input
                            type="text"
                            value={editingBusiness.is_master ? 'Yes' : 'No'}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                        <div className="form-group">
                          <label>Has Subsidiaries</label>
                          <input
                            type="text"
                            value={editingBusiness.has_subs ? 'Yes' : 'No'}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                      </div>
                    </div>

                    {/* Business Classification */}
                    <div className="form-section">
                      <h4>Business Classification</h4>
                      <div className="form-grid">
                        <div className="form-group">
                          <label>Business Type Code</label>
                          <input
                            type="text"
                            value={editingBusiness.businessType}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                        <div className="form-group">
                          <label>Business Category</label>
                          <input
                            type="text"
                            value={editingBusiness.businessCategory}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                      </div>
                    </div>

                    {/* Business Status */}
                    <div className="form-section">
                      <h4>Business Status</h4>
                      <div className="form-grid">
                        <div className="form-group">
                          <label>Status</label>
                          <input
                            type="text"
                            value={businessDetails.status}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                        <div className="form-group">
                          <label>Payment Status</label>
                          <input
                            type="text"
                            value={businessDetails.payment_status}
                            disabled
                            className="disabled-field"
                          />
                        </div>
                      </div>
                    </div>

                  </>
                )}

                {/* Revenue Analytics Tab */}
                {activeTab === 'orders' && (
                  <>
                    {/* Revenue Analytics */}
                    <div className="form-section">
                      <h4>Revenue Analytics</h4>
                      <div className="revenue-breakdown">
                        <div className="revenue-summary">
                          <div className="summary-item">
                            <span className="label">Total Orders</span>
                            <span className="value">{editingBusiness.total_orders}</span>
                          </div>
                          <div className="summary-item">
                            <span className="label">Total Revenue</span>
                            <span className="value">{formatCurrency(editingBusiness.total_revenue)}</span>
                          </div>
                        </div>

                        {editingBusiness.revenue_by_status && Object.keys(editingBusiness.revenue_by_status).length > 0 && (
                          <div className="revenue-by-status">
                            <h5>Revenue by Order Status</h5>
                            <div className="revenue-status-grid">
                              {Object.entries(editingBusiness.revenue_by_status).map(([status, data]) => (
                                <div key={status} className="revenue-status-item">
                                  <div className="status-header">
                                    <span className="status-name">{status}</span>
                                    <span className="order-count">{data.order_count} orders</span>
                                  </div>
                                  <div className="revenue-details">
                                    <div className="revenue-item">
                                      <span className="revenue-label">Actual Revenue:</span>
                                      <span className="revenue-value">{formatCurrency(data.revenue)}</span>
                                    </div>
                                    <div className="revenue-item">
                                      <span className="revenue-label">Total Amount:</span>
                                      <span className="revenue-value">{formatCurrency(data.total_amount)}</span>
                                    </div>
                                  </div>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                  </>
                )}

              </div>
            </div>

            {/* Fixed Footer */}
            <div className="modal-footer-fixed">
              <button
                className="btn-cancel-modern"
                onClick={handleCloseDetailsModal}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default BusinessManagement;
