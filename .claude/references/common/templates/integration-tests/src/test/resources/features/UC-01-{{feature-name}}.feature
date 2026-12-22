@UC-01
Feature: UC-01 Book a shipment
  As a shipper
  I want to book a shipment
  So that a carrier can collect it

  # Source: documentation/requirement/details_requirement.md#uc-01 · Interface: IF-01

  Background:
    Given I am signed in as "shipper"

  @SC-01.1 @smoke
  Scenario: SC-01.1 A valid shipment is booked
    When I book a shipment with reference "REF-1" from "Chennai" to "Bangalore" for pickup tomorrow
    Then the shipment is created with status "BOOKED"
    And I can retrieve it by its id

  @SC-01.2
  Scenario: SC-01.2 A duplicate reference is rejected
    Given a shipment with reference "REF-2" already exists
    When I book a shipment with reference "REF-2" from "Chennai" to "Bangalore" for pickup tomorrow
    Then the request is rejected with status 409 and code "CONFLICT"

  @SC-01.3
  Scenario Outline: SC-01.3 Incomplete bookings are rejected
    When I book a shipment with reference "<reference>" from "<origin>" to "Bangalore" for pickup tomorrow
    Then the request is rejected with status 400 and code "VALIDATION_FAILED"

    Examples:
      | reference | origin  |
      |           | Chennai |
      | REF-3     |         |

  @SC-01.4
  Scenario: SC-01.4 An anonymous caller cannot book
    Given I am not signed in
    When I book a shipment with reference "REF-4" from "Chennai" to "Bangalore" for pickup tomorrow
    Then the request is rejected as unauthenticated
