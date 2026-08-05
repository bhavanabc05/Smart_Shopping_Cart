#include <SPI.h>
#include <MFRC522.h>

const int buzzer_Pin = 5; 
#define SS_PIN 10
#define RST_PIN 9
MFRC522 mfrc522(SS_PIN, RST_PIN);   // Create MFRC522 instance.

struct item
{
  String item_name;
  String item_number;
  int item_price;
};

// --- PUT YOUR ACTUAL TAG UIDs HERE ---
const int number_of_item = 2;
const item item_list[number_of_item]= 
  {
  //Item Name       Item RFID Number             Item Price
  {"Green Tea",     "37 0D 9C 31",    70},
  {"Organic Oats",   "CA 6B D1 3E",   150}
  };

int bill_amount = 0;
int add_item_flag = 1;      // Default to adding items
int remove_item_flag = 0;

// Helper function to print a clean separator line
void printSeparator() {
  Serial.println("-------------------------");
}

void setup() 
{
  pinMode(buzzer_Pin, OUTPUT);
  
  Serial.begin(9600);   // Initiate a serial communication
  SPI.begin();          // Initiate SPI bus
  mfrc522.PCD_Init();   // Initiate MFRC522
  digitalWrite(buzzer_Pin, LOW); 
  
  Serial.println("=========================");
  Serial.println("      SMART TROLLEY      ");
  Serial.println("     BILLING SYSTEM      ");
  Serial.println("=========================");
  delay(2000);
  
  Serial.println("\n[CONTROLS]");
  Serial.println("Type 'A' + Enter -> Add Mode");
  Serial.println("Type 'R' + Enter -> Remove Mode");
  Serial.println("Type 'X' + Enter -> Reset Trolley\n");
  
  Serial.println("Start purchasing your items.");
  Serial.println("Scan an RFID tag to begin...");
}

void loop() 
{
  // --- SERIAL MONITOR CONTROLS ---
  // Check if you have typed something into the Serial Monitor
  if (Serial.available() > 0) {
    char command = Serial.read(); // Read the character
    command = toupper(command);   // Convert to uppercase just in case you typed 'a' instead of 'A'

    if (command == 'R') {
      add_item_flag = 0;
      remove_item_flag = 1;
      printSeparator();
      Serial.println("[MODE: REMOVE ITEM]");
      Serial.println("You can now remove items.");
    } 
    else if (command == 'A') {
      add_item_flag = 1;
      remove_item_flag = 0;
      printSeparator();
      Serial.println("[MODE: ADD ITEM]");
      Serial.println("You can now add items.");
    } 
    else if (command == 'X') {
      printSeparator();
      Serial.println("Resetting Trolley Data...");
      bill_amount = 0;
      add_item_flag = 1; // Default back to adding
      remove_item_flag = 0;
      delay(1000);
      Serial.println("\nStart Purchasing your items.");
      Serial.println("Scan an RFID tag to begin...");
    }
  }
  
  // --- RFID SCANNING LOGIC ---
  // Look for new cards
  if ( ! mfrc522.PICC_IsNewCardPresent()) 
  {
    return;
  }
  // Select one of the cards
  if ( ! mfrc522.PICC_ReadCardSerial()) 
  {
    return;
  }
  
  // Convert Tag UID into a string
  String content= "";
  for (byte i = 0; i < mfrc522.uid.size; i++) 
  {
     content.concat(String(mfrc522.uid.uidByte[i] < 0x10 ? " 0" : " "));
     content.concat(String(mfrc522.uid.uidByte[i], HEX));
  }
  content.toUpperCase();
  
  // Check if the scanned tag matches our inventory
  for(int i = 0 ;i < sizeof(item_list) ; i++)
  {
    if (content.substring(1) == item_list[i].item_number) 
    {
      if(add_item_flag == 1)
      {
          bill_amount = bill_amount + item_list[i].item_price;
          digitalWrite(buzzer_Pin, HIGH);
          delay(500);
          digitalWrite(buzzer_Pin, LOW); 
          
          printSeparator();
          Serial.print("ADDED: ");
          Serial.print(item_list[i].item_name);
          Serial.print(" | +");
          Serial.print(item_list[i].item_price);
          Serial.println(" Rs");
      }
      else if(remove_item_flag == 1)
      {
        if(bill_amount >= item_list[i].item_price) 
        {
          bill_amount = bill_amount - item_list[i].item_price;
          digitalWrite(buzzer_Pin, HIGH);
          delay(500);
          digitalWrite(buzzer_Pin, LOW);  
          
          printSeparator();
          Serial.print("REMOVED: ");
          Serial.print(item_list[i].item_name);
          Serial.print(" | -");
          Serial.print(item_list[i].item_price);
          Serial.println(" Rs");
        }
        else
        {
          printSeparator();
          Serial.println("Error: Cannot remove item.");
          Serial.println("Your trolley is empty!");
        }
      }
      
      // Print the total bill
      Serial.println();
      Serial.print(">>> TOTAL BILL: ");
      Serial.print(bill_amount);
      Serial.println(" Rs <<<");
      delay(2000); // Wait 2 seconds so it doesn't scan the same tag twice instantly
    }
  }
}
